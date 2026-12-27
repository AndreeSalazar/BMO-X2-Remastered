//! Source parser, no I/O. All syntax is explicit and bounded.
use crate::{Direction, Error, Key, Policy, Rule, Transport, Zone};
pub const MAX_SOURCE: usize = 16_384;
const MAX_LINE: usize = 256;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CompileError {
    pub line: usize,
    pub kind: Error,
}
fn number<T: core::str::FromStr>(s: &str) -> Result<T, Error> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return Err(Error::Syntax);
    }
    s.parse().map_err(|_| Error::Limit)
}
fn parse_rule(s: &str) -> Result<Rule, Error> {
    let mut t = s.split_ascii_whitespace();
    if t.next() != Some("allow") {
        return Err(Error::Syntax);
    }
    let direction = match t.next() {
        Some("ingress") => Direction::Ingress,
        Some("egress") => Direction::Egress,
        _ => return Err(Error::Syntax),
    };
    fn named<'a>(t: &mut impl Iterator<Item = &'a str>, name: &str) -> Result<&'a str, Error> {
        if t.next() != Some(name) {
            return Err(Error::Syntax);
        }
        t.next().ok_or(Error::Syntax)
    }
    let service = number(named(&mut t, "service")?)?;
    let principal = number(named(&mut t, "principal")?)?;
    let peer = number(named(&mut t, "peer")?)?;
    let transport = match t.next() {
        Some("tcp") => Transport::Tcp,
        Some("udp") => Transport::Udp,
        _ => return Err(Error::Syntax),
    };
    let port = number(named(&mut t, "port")?)?;
    let zone = match named(&mut t, "zone")? {
        "lab" => Zone::Lab,
        "loopback" => Zone::Loopback,
        "lan" => Zone::Lan,
        "internet" => Zone::Internet,
        _ => return Err(Error::Syntax),
    };
    let sessions = number(named(&mut t, "sessions")?)?;
    let bytes = number(named(&mut t, "bytes")?)?;
    let ms = number(named(&mut t, "ms")?)?;
    if t.next().is_some() {
        return Err(Error::Syntax);
    }
    Ok(Rule {
        key: Key {
            direction,
            transport,
            zone,
            port,
            service,
            principal,
            peer,
        },
        sessions,
        bytes,
        ms,
    })
}
pub fn compile(source: &str) -> Result<Policy, CompileError> {
    let err = |line, kind| CompileError { line, kind };
    if source.len() > MAX_SOURCE {
        return Err(err(0, Error::Limit));
    }
    for (i, b) in source.bytes().enumerate() {
        if !(b == b'\n'
            || b == b'\t'
            || (b == b'\r' && source.as_bytes().get(i + 1) == Some(&b'\n'))
            || (0x20..=0x7e).contains(&b))
        {
            return Err(err(0, Error::Syntax));
        }
    }
    let mut stage = 0;
    let mut p = Policy::deny_all();
    for (i, line) in source.lines().enumerate() {
        let lineno = i + 1;
        if line.len() > MAX_LINE {
            return Err(err(lineno, Error::Limit));
        }
        let line = line.trim_ascii();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        match stage {
            0 => {
                if line != "redz 1" {
                    return Err(err(lineno, Error::Version));
                }
                stage = 1;
            }
            1 => {
                if line != "default deny" {
                    return Err(err(lineno, Error::Syntax));
                }
                stage = 2;
            }
            _ => {
                p.insert(parse_rule(line).map_err(|e| err(lineno, e))?)
                    .map_err(|e| err(lineno, e))?;
            }
        }
    }
    if stage != 2 {
        return Err(err(0, Error::Syntax));
    }
    Ok(p)
}
