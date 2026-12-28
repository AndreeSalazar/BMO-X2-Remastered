//! RED-0: bounded, offline HTTP wire codecs. No transport or authority.
#![no_std]
#![forbid(unsafe_code)]
pub mod h1;
pub mod h2;
pub mod h3;
pub mod redz;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    NeedMore,
    Limit,
    Syntax,
    Framing,
    Unsupported,
    Truncated,
}

pub const MAX_START: usize = 8192;
pub const MAX_FIELDS: usize = 64;
pub const MAX_HEAD: usize = 32768;
pub const MAX_BODY: usize = 65536;
pub const MAX_CHUNKS: usize = 256;
pub const MAX_CHUNK_WIRE: usize = 131072;
pub const MAX_CHUNK_LINE: usize = 1024;
pub const MAX_TRAILERS: usize = 4096;

pub(crate) fn token(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b"!#$%&'*+-.^`_|~".contains(&b)
}

pub(crate) fn decimal(bytes: &[u8]) -> Result<u64, Error> {
    if bytes.is_empty() {
        return Err(Error::Syntax);
    }
    bytes.iter().try_fold(0u64, |n, &b| {
        if !b.is_ascii_digit() {
            return Err(Error::Syntax);
        }
        n.checked_mul(10)
            .and_then(|n| n.checked_add(u64::from(b - b'0')))
            .ok_or(Error::Limit)
    })
}
