//! RFC 9113 wire frame boundaries only; no HPACK or stream state.
use crate::Error;
pub const DEFAULT_MAX: usize = 16_384;
pub const RFC_MAX: usize = 16_777_215;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frame<'a> {
    pub kind: u8,
    pub flags: u8,
    pub stream: u32,
    pub payload: &'a [u8],
    pub consumed: usize,
}
/// Decode a single frame with an explicit negotiated/local cap.
/// Frame semantics and connection state MUST be validated by a later layer.
pub fn frame(input: &[u8], max: usize) -> Result<Frame<'_>, Error> {
    if !(DEFAULT_MAX..=RFC_MAX).contains(&max) {
        return Err(Error::Limit);
    }
    let h = input.get(..9).ok_or(Error::NeedMore)?;
    let len = (usize::from(h[0]) << 16) | (usize::from(h[1]) << 8) | usize::from(h[2]);
    if len > max {
        return Err(Error::Limit);
    }
    let consumed = 9 + len;
    let payload = input.get(9..consumed).ok_or(Error::NeedMore)?;
    let stream = u32::from_be_bytes([h[5] & 0x7f, h[6], h[7], h[8]]);
    Ok(Frame {
        kind: h[3],
        flags: h[4],
        stream,
        payload,
        consumed,
    })
}

/// Validate known frame-local invariants. Does not authorize stream state,
/// direction, HPACK, continuation ordering, or flow control.
pub fn validate_known(f: Frame<'_>) -> Result<(), Error> {
    let p = f.payload;
    let on_stream = || {
        if f.stream == 0 {
            Err(Error::Framing)
        } else {
            Ok(())
        }
    };
    let on_connection = || {
        if f.stream != 0 {
            Err(Error::Framing)
        } else {
            Ok(())
        }
    };
    let size = |n| {
        if p.len() == n {
            Ok(())
        } else {
            Err(Error::Framing)
        }
    };
    let unpad = || {
        if f.flags & 8 == 0 {
            return Ok(p);
        }
        let padding = usize::from(*p.first().ok_or(Error::Framing)?);
        let end = p.len().checked_sub(padding).ok_or(Error::Framing)?;
        if end < 1 {
            return Err(Error::Framing);
        }
        Ok(&p[1..end])
    };
    let stream_id = |bytes: &[u8]| -> Result<u32, Error> {
        let b = bytes.get(..4).ok_or(Error::Framing)?;
        Ok(u32::from_be_bytes([b[0] & 0x7f, b[1], b[2], b[3]]))
    };
    match f.kind {
        0 => {
            on_stream()?;
            unpad()?;
        }
        1 => {
            on_stream()?;
            let header = unpad()?;
            if f.flags & 0x20 != 0 && (header.len() < 5 || stream_id(header)? == f.stream) {
                return Err(Error::Framing);
            }
        }
        2 => {
            on_stream()?;
            size(5)?;
            if stream_id(p)? == f.stream {
                return Err(Error::Framing);
            }
        }
        3 => {
            on_stream()?;
            size(4)?;
        }
        4 => {
            on_connection()?;
            if f.flags & 1 != 0 {
                size(0)?;
            }
            if !p.len().is_multiple_of(6) {
                return Err(Error::Framing);
            }
            for s in p.as_chunks::<6>().0 {
                let id = u16::from_be_bytes([s[0], s[1]]);
                let v = u32::from_be_bytes([s[2], s[3], s[4], s[5]]);
                if (id == 2 && v > 1)
                    || (id == 4 && v > 0x7fff_ffff)
                    || (id == 5 && !(DEFAULT_MAX as u32..=RFC_MAX as u32).contains(&v))
                    || (id == 8 && v > 1)
                {
                    return Err(Error::Framing);
                }
            }
        }
        5 => {
            on_stream()?;
            if stream_id(unpad()?)? == 0 {
                return Err(Error::Framing);
            }
        }
        6 => {
            on_connection()?;
            size(8)?;
        }
        7 => {
            on_connection()?;
            if p.len() < 8 {
                return Err(Error::Framing);
            }
        }
        8 => {
            size(4)?;
            if stream_id(p)? == 0 {
                return Err(Error::Framing);
            }
        }
        9 => {
            on_stream()?;
        }
        _ => {} // Unknown extension types are opaque at this layer.
    }
    Ok(())
}
