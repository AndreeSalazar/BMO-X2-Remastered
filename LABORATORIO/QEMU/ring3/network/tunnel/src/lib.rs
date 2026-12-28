//! Restricted HTTP CONNECT tunnel for local lab. No TLS decryption.
//! Exact target is a trusted registry route, not a general-purpose proxy.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{self as rz, Direction, Key, RustBridge, Session};
pub const TARGET: &[u8] = b"www.youtube.com:443";
pub const MAX_HEAD: usize = 4096;
pub const OK: &[u8] = b"HTTP/1.1 200 Connection Established\r\n\r\n";
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    TooLarge,
    Malformed,
    Target,
    Header,
    Closed,
    Policy(rz::Error),
}
impl From<rz::Error> for Error {
    fn from(e: rz::Error) -> Self {
        Self::Policy(e)
    }
}
#[derive(Debug, PartialEq, Eq)]
pub struct Permit {
    _private: (),
}
pub struct Connect {
    bytes: [u8; MAX_HEAD],
    len: usize,
    done: bool,
}
impl Default for Connect {
    fn default() -> Self {
        Self::new()
    }
}
impl Connect {
    pub const fn new() -> Self {
        Self {
            bytes: [0; MAX_HEAD],
            len: 0,
            done: false,
        }
    }
    pub fn feed(&mut self, part: &[u8]) -> Result<Option<Permit>, Error> {
        if self.done {
            return Err(Error::Closed);
        }
        let n = self.len.checked_add(part.len()).ok_or(Error::TooLarge)?;
        if n > MAX_HEAD {
            self.done = true;
            return Err(Error::TooLarge);
        }
        self.bytes[self.len..n].copy_from_slice(part);
        self.len = n;
        if !self.bytes[..n].windows(4).any(|x| x == b"\r\n\r\n") {
            return Ok(None);
        }
        self.done = true;
        parse(&self.bytes[..n])?;
        Ok(Some(Permit { _private: () }))
    }
}
fn parse(input: &[u8]) -> Result<(), Error> {
    if !input.ends_with(b"\r\n\r\n") || !input.is_ascii() {
        return Err(Error::Malformed);
    }
    if input.iter().enumerate().any(|(i, b)| {
        (*b == b'\n' && (i == 0 || input[i - 1] != b'\r'))
            || (*b == b'\r' && input.get(i + 1) != Some(&b'\n'))
    }) {
        return Err(Error::Malformed);
    }
    // Reject every extra message or coalesced pre-authorization TLS bytes.
    let end = input
        .windows(4)
        .position(|x| x == b"\r\n\r\n")
        .ok_or(Error::Malformed)?;
    if end + 4 != input.len() {
        return Err(Error::Malformed);
    }
    let mut lines = input[..end + 2].split(|b| *b == b'\n');
    let first = lines
        .next()
        .ok_or(Error::Malformed)?
        .strip_suffix(b"\r")
        .ok_or(Error::Malformed)?;
    let mut parts = first.split(|v| *v == b' ');
    if parts.next() != Some(b"CONNECT") {
        return Err(Error::Malformed);
    }
    if parts.next() != Some(TARGET) {
        return Err(Error::Target);
    }
    if parts.next() != Some(b"HTTP/1.1") || parts.next().is_some() {
        return Err(Error::Malformed);
    }
    let mut flags = 0u8;
    let mut count = 0;
    for line in lines {
        if line.is_empty() {
            continue;
        }
        count += 1;
        if count > 8 {
            return Err(Error::TooLarge);
        }
        let line = line.strip_suffix(b"\r").ok_or(Error::Malformed)?;
        let at = line.iter().position(|x| *x == b':').ok_or(Error::Header)?;
        let (name, rest) = line.split_at(at);
        let value = rest[1..].strip_prefix(b" ").ok_or(Error::Header)?;
        if value.is_empty() || value.iter().any(|b| !(0x20..=0x7e).contains(b)) {
            return Err(Error::Header);
        }
        let bit = if name.eq_ignore_ascii_case(b"Host") {
            if value != TARGET {
                return Err(Error::Target);
            }
            1
        } else if name.eq_ignore_ascii_case(b"Proxy-Connection") {
            if !value.eq_ignore_ascii_case(b"keep-alive") && !value.eq_ignore_ascii_case(b"close") {
                return Err(Error::Header);
            }
            2
        } else if name.eq_ignore_ascii_case(b"User-Agent") {
            4
        } else {
            return Err(Error::Header);
        };
        if flags & bit != 0 {
            return Err(Error::Header);
        }
        flags |= bit;
    }
    if flags & 1 == 0 {
        return Err(Error::Header);
    }
    Ok(())
}
const ALLOW: &str = "redz 1\ndefault deny\nallow ingress service 8 principal 42 peer 43 tcp port 443 zone lab sessions 1 bytes 1048576 ms 60000\nallow egress service 8 principal 42 peer 43 tcp port 443 zone lab sessions 1 bytes 262144 ms 60000\n";
const DENY: &str = "redz 1\ndefault deny\nallow ingress service 8 principal 42 peer 43 tcp port 443 zone lab sessions 1 bytes 1048576 ms 60000\n";
pub struct Tunnel {
    gate: RustBridge,
    in_key: Key,
    out_key: Key,
    ingress: Session,
    egress: Session,
    pub inbound: u32,
    pub outbound: u32,
    closed: bool,
}
impl Tunnel {
    // Call only after the exact CONNECT parser succeeded and local registry
    // selected the one fixed destination. Lab identity is not authentication.
    pub fn open(_permit: Permit, deny: bool, now: u64) -> Result<Self, Error> {
        let ceiling = rz::compile(ALLOW).map_err(|_| Error::Malformed)?;
        let request = rz::compile(if deny { DENY } else { ALLOW }).map_err(|_| Error::Malformed)?;
        let in_key = ceiling
            .rules()
            .find(|r| r.key.direction == Direction::Ingress)
            .ok_or(Error::Malformed)?
            .key;
        let out_key = Key {
            direction: Direction::Egress,
            ..in_key
        };
        let mut image = [0; rz::MAX_IMAGE];
        let size = rz::encode(&request, &mut image)?;
        let mut gate = RustBridge::load(&image[..size], &ceiling, 1, now)?;
        let ingress = gate.open(in_key, now)?;
        let egress = gate.open(out_key, now)?;
        Ok(Self {
            gate,
            in_key,
            out_key,
            ingress,
            egress,
            inbound: 0,
            outbound: 0,
            closed: false,
        })
    }
    // Return a borrow only after charging the exact bytes. No refund if
    // downstream IO fails: caller must close both sockets.
    pub fn charge(&mut self, d: Direction, bytes: &[u8], now: u64) -> Result<(), Error> {
        if self.closed {
            return Err(Error::Closed);
        }
        let result = match d {
            Direction::Ingress => {
                self.gate
                    .dispatch(&self.ingress, self.in_key, bytes, now, |_| ())
            }
            Direction::Egress => self
                .gate
                .dispatch(&self.egress, self.out_key, bytes, now, |_| ()),
        };
        if let Err(e) = result {
            self.close();
            return Err(e.into());
        }
        match d {
            Direction::Ingress => self.inbound += bytes.len() as u32,
            Direction::Egress => self.outbound += bytes.len() as u32,
        }
        Ok(())
    }
    pub fn close(&mut self) {
        let _ = self.gate.revoke(2);
        self.closed = true;
    }
}
