//! Strict HTTP/1.1 origin profile: request and response framing (RFC 9112).
use crate::{
    Error, MAX_BODY, MAX_CHUNK_LINE, MAX_CHUNK_WIRE, MAX_CHUNKS, MAX_FIELDS, MAX_HEAD, MAX_START,
    MAX_TRAILERS, decimal, token,
};
pub mod write;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Field<'a> {
    pub name: &'a [u8],
    pub value: &'a [u8],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Fields<'a> {
    bytes: &'a [u8],
}
impl<'a> Fields<'a> {
    pub fn iter(self) -> impl Iterator<Item = Field<'a>> {
        self.bytes
            .split_inclusive(|&b| b == b'\n')
            .filter_map(|line| field(line.strip_suffix(b"\r\n")?).ok())
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Chunked<'a> {
    wire: &'a [u8],
    decoded_len: usize,
    trailers: Fields<'a>,
}
impl<'a> Chunked<'a> {
    pub fn decoded_len(self) -> usize {
        self.decoded_len
    }
    pub fn trailers(self) -> Fields<'a> {
        self.trailers
    }
    /// All framing was already checked; copy only validated payload.
    pub fn copy_decoded(self, out: &mut [u8]) -> Result<usize, Error> {
        if out.len() < self.decoded_len {
            return Err(Error::Limit);
        }
        let (mut pos, mut written) = (0, 0);
        loop {
            let (size, next) = chunk_size(self.wire, pos)?;
            if size == 0 {
                return Ok(written);
            }
            let end = next.checked_add(size).ok_or(Error::Limit)?;
            let to = written + size;
            out.get_mut(written..to)
                .ok_or(Error::Framing)?
                .copy_from_slice(self.wire.get(next..end).ok_or(Error::Framing)?);
            written = to;
            pos = end + 2;
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Body<'a> {
    Empty,
    Fixed(&'a [u8]),
    Chunked(Chunked<'a>),
    CloseDelimited(&'a [u8]),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Request<'a> {
    pub method: &'a [u8],
    /// Raw, validated origin-form; routing/normalization is a separate contract.
    pub target: &'a [u8],
    pub host: &'a [u8],
    pub fields: Fields<'a>,
    pub body: Body<'a>,
    pub consumed: usize,
    pub close: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Response<'a> {
    pub status: u16,
    pub fields: Fields<'a>,
    pub body: Body<'a>,
    pub consumed: usize,
    pub close: bool,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RequestContext {
    Ordinary,
    Head,
}

fn line(input: &[u8], pos: usize, max: usize) -> Result<(&[u8], usize), Error> {
    let rest = input.get(pos..).ok_or(Error::NeedMore)?;
    // Search only the permitted prefix, with one additional CRLF.
    for (i, &b) in rest.iter().take(max.saturating_add(2)).enumerate() {
        if b == b'\n' {
            if i == 0 || rest[i - 1] != b'\r' || i - 1 > max {
                return Err(Error::Syntax);
            }
            return Ok((&rest[..i - 1], pos + i + 1));
        }
        if b == b'\r' && rest.get(i + 1).is_some_and(|&v| v != b'\n') {
            return Err(Error::Syntax);
        }
    }
    if rest.len() >= max.saturating_add(2) {
        Err(Error::Limit)
    } else {
        Err(Error::NeedMore)
    }
}
fn trim_ows(v: &[u8]) -> &[u8] {
    let start = v
        .iter()
        .position(|&b| !matches!(b, b' ' | b'\t'))
        .unwrap_or(v.len());
    let end = v
        .iter()
        .rposition(|&b| !matches!(b, b' ' | b'\t'))
        .map_or(start, |n| n + 1);
    &v[start..end]
}
fn val_byte(b: u8) -> bool {
    b == b'\t' || (b >= 0x20 && b != 0x7f)
}
fn field(row: &[u8]) -> Result<Field<'_>, Error> {
    let colon = row.iter().position(|&b| b == b':').ok_or(Error::Syntax)?;
    let (name, rest) = row.split_at(colon);
    let value = trim_ows(&rest[1..]);
    if name.is_empty() || !name.iter().copied().all(token) || !value.iter().copied().all(val_byte) {
        return Err(Error::Syntax);
    }
    Ok(Field { name, value })
}
fn eq(a: &[u8], b: &[u8]) -> bool {
    a.eq_ignore_ascii_case(b)
}

pub(crate) fn valid_host(v: &[u8]) -> bool {
    let valid_port = |p: &[u8]| !p.is_empty() && decimal(p).is_ok_and(|n| n <= 65535);
    if let Some(after) = v.strip_prefix(b"[") {
        let Some(end) = after.iter().position(|&b| b == b']') else {
            return false;
        };
        let Ok(addr) = core::str::from_utf8(&after[..end]) else {
            return false;
        };
        if addr.parse::<core::net::Ipv6Addr>().is_err() {
            return false;
        }
        let tail = &after[end + 1..];
        return tail.is_empty() || tail.strip_prefix(b":").is_some_and(valid_port);
    }
    let mut parts = v.split(|&b| b == b':');
    let Some(host) = parts.next() else {
        return false;
    };
    if host.is_empty()
        || !host
            .iter()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-'))
    {
        return false;
    }
    let port = parts.next();
    parts.next().is_none() && port.is_none_or(valid_port)
}
pub(crate) fn valid_target(t: &[u8]) -> bool {
    if !t.starts_with(b"/") {
        return false;
    }
    let mut i = 0;
    while i < t.len() {
        let b = t[i];
        if b == b'%' {
            if !t.get(i + 1).is_some_and(u8::is_ascii_hexdigit)
                || !t.get(i + 2).is_some_and(u8::is_ascii_hexdigit)
            {
                return false;
            }
            i += 3;
        } else {
            if !(b.is_ascii_alphanumeric() || b"-._~!$&'()*+,;=:@/?".contains(&b)) {
                return false;
            }
            i += 1;
        }
    }
    true
}

#[derive(Default)]
struct Meta<'a> {
    host: Option<&'a [u8]>,
    length: Option<u64>,
    chunked: bool,
    close: bool,
}
fn headers(input: &[u8], start: usize) -> Result<(Fields<'_>, Meta<'_>, usize), Error> {
    let (mut pos, mut count) = (start, 0);
    let mut meta = Meta::default();
    loop {
        let room = MAX_HEAD.checked_sub(pos).ok_or(Error::Limit)?;
        if room < 2 {
            return Err(Error::Limit);
        }
        let (row, next) = line(input, pos, room - 2)?;
        if row.is_empty() {
            return Ok((
                Fields {
                    bytes: &input[start..pos],
                },
                meta,
                next,
            ));
        }
        count += 1;
        if count > MAX_FIELDS {
            return Err(Error::Limit);
        }
        let f = field(row)?;
        if eq(f.name, b"host") {
            if meta.host.is_some() || !valid_host(f.value) {
                return Err(Error::Syntax);
            }
            meta.host = Some(f.value);
        } else if eq(f.name, b"content-length") {
            // Strict local policy: all repeated or comma-list lengths are rejected.
            if meta.length.is_some() {
                return Err(Error::Framing);
            }
            meta.length = Some(decimal(f.value)?);
        } else if eq(f.name, b"transfer-encoding") {
            if meta.chunked {
                return Err(Error::Framing);
            }
            if !eq(f.value, b"chunked") {
                return Err(Error::Unsupported);
            }
            meta.chunked = true;
        } else if eq(f.name, b"upgrade") {
            return Err(Error::Unsupported);
        } else if eq(f.name, b"connection") {
            for value in f.value.split(|&b| b == b',') {
                let value = trim_ows(value);
                if value.is_empty() || !value.iter().copied().all(token) {
                    return Err(Error::Syntax);
                }
                if eq(value, b"close") {
                    meta.close = true;
                } else if !eq(value, b"keep-alive") {
                    return Err(Error::Unsupported);
                }
            }
        }
        if meta.chunked && meta.length.is_some() {
            return Err(Error::Framing);
        }
        pos = next;
    }
}

fn ows(row: &[u8], i: &mut usize) {
    while row.get(*i).is_some_and(|b| matches!(b, b' ' | b'\t')) {
        *i += 1;
    }
}
/// Validate chunk-ext syntax without interpreting extensions.
fn extensions(row: &[u8], mut i: usize) -> Result<(), Error> {
    while i < row.len() {
        ows(row, &mut i);
        if row.get(i) != Some(&b';') {
            return Err(Error::Syntax);
        }
        i += 1;
        ows(row, &mut i);
        let name = i;
        while row.get(i).copied().is_some_and(token) {
            i += 1;
        }
        if i == name {
            return Err(Error::Syntax);
        }
        let after_name = i;
        ows(row, &mut i);
        if row.get(i) == Some(&b'=') {
            i += 1;
            ows(row, &mut i);
            if row.get(i) == Some(&b'"') {
                i += 1;
                loop {
                    let b = *row.get(i).ok_or(Error::Syntax)?;
                    i += 1;
                    if b == b'"' {
                        break;
                    }
                    if b == b'\\' {
                        let escaped = *row.get(i).ok_or(Error::Syntax)?;
                        i += 1;
                        if !val_byte(escaped) {
                            return Err(Error::Syntax);
                        }
                    } else if !val_byte(b) {
                        return Err(Error::Syntax);
                    }
                }
            } else {
                let first = i;
                while row.get(i).copied().is_some_and(token) {
                    i += 1;
                }
                if first == i {
                    return Err(Error::Syntax);
                }
            }
        } else {
            i = after_name;
        }
    }
    Ok(())
}
fn chunk_size(input: &[u8], pos: usize) -> Result<(usize, usize), Error> {
    let (row, next) = line(input, pos, MAX_CHUNK_LINE)?;
    let digits = row.iter().take_while(|b| b.is_ascii_hexdigit()).count();
    if digits == 0 {
        return Err(Error::Syntax);
    }
    let size = row[..digits].iter().try_fold(0usize, |n, &b| {
        let digit = match b {
            b'0'..=b'9' => b - b'0',
            b'a'..=b'f' => b - b'a' + 10,
            b'A'..=b'F' => b - b'A' + 10,
            _ => return Err(Error::Syntax),
        };
        n.checked_mul(16)
            .and_then(|n| n.checked_add(usize::from(digit)))
            .ok_or(Error::Limit)
    })?;
    extensions(row, digits)?;
    Ok((size, next))
}

fn chunked(input: &[u8], start: usize) -> Result<(Body<'_>, usize), Error> {
    let (mut pos, mut decoded, mut count) = (start, 0usize, 0usize);
    loop {
        let (size, next) = chunk_size(input, pos)?;
        if next - start > MAX_CHUNK_WIRE {
            return Err(Error::Limit);
        }
        if size == 0 {
            let (mut p, mut n) = (next, 0);
            loop {
                let room = MAX_TRAILERS.checked_sub(p - next).ok_or(Error::Limit)?;
                if room < 2 {
                    return Err(Error::Limit);
                }
                let (row, end) = line(input, p, room - 2)?;
                if end - start > MAX_CHUNK_WIRE {
                    return Err(Error::Limit);
                }
                if row.is_empty() {
                    return Ok((
                        Body::Chunked(Chunked {
                            wire: &input[start..end],
                            decoded_len: decoded,
                            trailers: Fields {
                                bytes: &input[next..p],
                            },
                        }),
                        end,
                    ));
                }
                n += 1;
                if n > MAX_FIELDS {
                    return Err(Error::Limit);
                }
                let f = field(row)?;
                // Only a harmless explicit trailer vocabulary for this offline profile.
                if !(eq(f.name, b"digest")
                    || eq(f.name, b"content-digest")
                    || eq(f.name, b"repr-digest"))
                {
                    return Err(Error::Unsupported);
                }
                p = end;
            }
        }
        count += 1;
        decoded = decoded.checked_add(size).ok_or(Error::Limit)?;
        if count > MAX_CHUNKS || decoded > MAX_BODY {
            return Err(Error::Limit);
        }
        let end = next.checked_add(size).ok_or(Error::Limit)?;
        let payload_end = end.checked_add(2).ok_or(Error::Limit)?;
        if payload_end - start > MAX_CHUNK_WIRE {
            return Err(Error::Limit);
        }
        let crlf = input.get(end..payload_end).ok_or(Error::NeedMore)?;
        if crlf != b"\r\n" {
            return Err(Error::Framing);
        }
        pos = payload_end;
    }
}

fn fixed(input: &[u8], start: usize, n: u64) -> Result<(Body<'_>, usize), Error> {
    if n > MAX_BODY as u64 {
        return Err(Error::Limit);
    }
    let end = start + n as usize;
    let body = input.get(start..end).ok_or(Error::NeedMore)?;
    Ok((Body::Fixed(body), end))
}

/// Parse exactly one message; no I/O. On NeedMore, retain the original bytes.
/// Every other error is terminal for this connection in the local profile.
pub fn request(input: &[u8]) -> Result<Request<'_>, Error> {
    let (first, start) = line(input, 0, MAX_START)?;
    let mut p = first.split(|&b| b == b' ');
    let method = p.next().ok_or(Error::Syntax)?;
    let target = p.next().ok_or(Error::Syntax)?;
    let version = p.next().ok_or(Error::Syntax)?;
    if p.next().is_some()
        || method.is_empty()
        || !method.iter().copied().all(token)
        || target.is_empty()
    {
        return Err(Error::Syntax);
    }
    if version != b"HTTP/1.1" || method == b"CONNECT" {
        return Err(Error::Unsupported);
    }
    if !(valid_target(target) || (method == b"OPTIONS" && target == b"*")) {
        return Err(Error::Unsupported);
    }
    let (fields, meta, start) = headers(input, start)?;
    let host = meta.host.ok_or(Error::Syntax)?;
    let (body, consumed) = if meta.chunked {
        chunked(input, start)?
    } else if let Some(n) = meta.length {
        fixed(input, start, n)?
    } else {
        (Body::Empty, start)
    };
    Ok(Request {
        method,
        target,
        host,
        fields,
        body,
        consumed,
        close: meta.close,
    })
}

/// Response framing needs the originating request context and explicit EOF.
/// CONNECT and switching protocols are outside this standalone profile.
pub fn response(input: &[u8], context: RequestContext, eof: bool) -> Result<Response<'_>, Error> {
    let parse = || {
        let (first, start) = line(input, 0, MAX_START)?;
        let mut p = first.splitn(3, |&b| b == b' ');
        if p.next() != Some(b"HTTP/1.1".as_slice()) {
            return Err(Error::Unsupported);
        }
        let code = p.next().ok_or(Error::Syntax)?;
        let reason = p.next().ok_or(Error::Syntax)?;
        if code.len() != 3 || !reason.iter().copied().all(val_byte) {
            return Err(Error::Syntax);
        }
        let status = decimal(code)? as u16;
        if !(100..=599).contains(&status) {
            return Err(Error::Syntax);
        }
        if status == 101 {
            return Err(Error::Unsupported);
        }
        let (fields, meta, start) = headers(input, start)?;
        let no_body =
            context == RequestContext::Head || status < 200 || status == 204 || status == 304;
        if (status < 200 || status == 204) && (meta.chunked || meta.length.is_some()) {
            return Err(Error::Framing);
        }
        let mut close = meta.close;
        let (body, consumed) = if no_body {
            (Body::Empty, start)
        } else if meta.chunked {
            chunked(input, start)?
        } else if let Some(n) = meta.length {
            fixed(input, start, n)?
        } else {
            close = true;
            if input.len() - start > MAX_BODY {
                return Err(Error::Limit);
            }
            if !eof {
                return Err(Error::NeedMore);
            }
            (Body::CloseDelimited(&input[start..]), input.len())
        };
        Ok(Response {
            status,
            fields,
            body,
            consumed,
            close,
        })
    };
    match parse() {
        Err(Error::NeedMore) if eof => Err(Error::Truncated),
        others => others,
    }
}
