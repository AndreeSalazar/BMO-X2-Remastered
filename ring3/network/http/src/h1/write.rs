//! Minimal canonical fixed-length messages for the offline origin profile.
use super::{valid_host, valid_target};
use crate::{Error, MAX_BODY, MAX_HEAD, MAX_START, token};
fn decimal(n: usize, out: &mut [u8; 20]) -> &[u8] {
    let mut n = n;
    let mut at = out.len();
    loop {
        at -= 1;
        out[at] = b'0' + (n % 10) as u8;
        n /= 10;
        if n == 0 {
            return &out[at..];
        }
    }
}
fn join(out: &mut [u8], parts: &[&[u8]]) -> Result<usize, Error> {
    let n = parts
        .iter()
        .try_fold(0usize, |a, p| a.checked_add(p.len()).ok_or(Error::Limit))?;
    if out.len() < n {
        return Err(Error::Limit);
    }
    let mut pos = 0;
    for p in parts {
        out[pos..pos + p.len()].copy_from_slice(p);
        pos += p.len();
    }
    Ok(pos)
}
pub fn request(
    out: &mut [u8],
    method: &[u8],
    target: &[u8],
    host: &[u8],
    body: &[u8],
) -> Result<usize, Error> {
    if method.is_empty() || !method.iter().copied().all(token) || !valid_host(host) {
        return Err(Error::Syntax);
    }
    if method == b"CONNECT" || !(valid_target(target) || (method == b"OPTIONS" && target == b"*")) {
        return Err(Error::Unsupported);
    }
    if body.len() > MAX_BODY
        || method.len().saturating_add(target.len()).saturating_add(10) > MAX_START
    {
        return Err(Error::Limit);
    }
    let mut length = [0; 20];
    let length = decimal(body.len(), &mut length);
    let parts = &[
        method,
        b" ",
        target,
        b" HTTP/1.1\r\nHost: ",
        host,
        b"\r\nContent-Length: ",
        length,
        b"\r\nConnection: close\r\n\r\n",
    ];
    let head = parts
        .iter()
        .map(|p| p.len())
        .try_fold(0usize, |a, p| a.checked_add(p).ok_or(Error::Limit))?;
    if head > MAX_HEAD || out.len() < head + body.len() {
        return Err(Error::Limit);
    }
    let n = join(out, parts)?;
    out[n..n + body.len()].copy_from_slice(body);
    Ok(n + body.len())
}
pub fn response(out: &mut [u8], status: u16, body: &[u8]) -> Result<usize, Error> {
    if !(200..=599).contains(&status)
        || matches!(status, 204 | 304)
        || (status == 205 && !body.is_empty())
    {
        return Err(Error::Unsupported);
    }
    if body.len() > MAX_BODY {
        return Err(Error::Limit);
    }
    let mut status_bytes = [0; 20];
    let code = decimal(usize::from(status), &mut status_bytes);
    let mut length = [0; 20];
    let length = decimal(body.len(), &mut length);
    join(
        out,
        &[
            b"HTTP/1.1 ",
            code,
            b" \r\nContent-Length: ",
            length,
            b"\r\nConnection: close\r\n\r\n",
            body,
        ],
    )
}
