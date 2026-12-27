//! RFC 9000 varint and RFC 9114 frame boundaries, not QUIC or QPACK.
use crate::Error;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frame<'a> {
    pub kind: u64,
    pub payload: &'a [u8],
    pub consumed: usize,
}

pub fn varint(bytes: &[u8]) -> Result<(u64, usize), Error> {
    let first = *bytes.first().ok_or(Error::NeedMore)?;
    let count = 1usize << (first >> 6);
    let encoded = bytes.get(..count).ok_or(Error::NeedMore)?;
    let mut n = u64::from(first & 0x3f);
    for &b in &encoded[1..] {
        n = (n << 8) | u64::from(b);
    }
    Ok((n, count))
}
/// A stream frame only. No inference about SETTINGS, stream role, or validity.
pub fn frame(input: &[u8], max: usize) -> Result<Frame<'_>, Error> {
    let (kind, a) = varint(input)?;
    let (len, b) = varint(&input[a..])?;
    let len = usize::try_from(len).map_err(|_| Error::Limit)?;
    if len > max {
        return Err(Error::Limit);
    }
    let start = a + b;
    let consumed = start.checked_add(len).ok_or(Error::Limit)?;
    let payload = input.get(start..consumed).ok_or(Error::NeedMore)?;
    Ok(Frame {
        kind,
        payload,
        consumed,
    })
}

/// Bounded parser for SETTINGS payloads, RFC 9114 frame-local constraints.
/// Unknown IDs are retained only as IDs for duplicate detection, not acted on.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Settings {
    pub qpack_capacity: Option<u64>,
    pub field_section_size: Option<u64>,
    pub blocked_streams: Option<u64>,
    pub count: usize,
}
pub fn settings(payload: &[u8]) -> Result<Settings, Error> {
    let mut out = Settings::default();
    let mut seen = [0u64; 64];
    let mut offset = 0;
    while offset < payload.len() {
        let (id, a) = varint(&payload[offset..]).map_err(|_| Error::Framing)?;
        offset += a;
        let (value, b) = varint(&payload[offset..]).map_err(|_| Error::Framing)?;
        offset += b;
        if out.count == seen.len() {
            return Err(Error::Limit);
        }
        if seen[..out.count].contains(&id) || matches!(id, 2..=5) {
            return Err(Error::Framing);
        }
        seen[out.count] = id;
        out.count += 1;
        match id {
            1 => out.qpack_capacity = Some(value),
            6 => out.field_section_size = Some(value),
            7 => out.blocked_streams = Some(value),
            8 if value > 1 => return Err(Error::Framing),
            _ => {}
        }
    }
    Ok(out)
}
#[derive(Default, Debug)]
pub struct Control {
    started: bool,
}
impl Control {
    /// Validates first SETTINGS and basic control-frame boundaries only.
    /// Legal stream role, direction, GOAWAY IDs and QPACK are future layers.
    pub fn receive(&mut self, frame: Frame<'_>) -> Result<Option<Settings>, Error> {
        if !self.started {
            if frame.kind != 4 {
                return Err(Error::Framing);
            }
            let s = settings(frame.payload)?;
            self.started = true;
            return Ok(Some(s));
        }
        match frame.kind {
            0 | 1 | 4 | 5 => Err(Error::Framing),
            3 | 7 | 13 => {
                let (_, n) = varint(frame.payload).map_err(|_| Error::Framing)?;
                if n != frame.payload.len() {
                    return Err(Error::Framing);
                }
                Ok(None)
            }
            // Reserved HTTP/2 frame types are forbidden in HTTP/3.
            2 | 6 | 8 | 9 => Err(Error::Framing),
            _ => Ok(None),
        }
    }
}
