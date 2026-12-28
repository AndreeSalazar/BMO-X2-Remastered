//! Deterministic LE wire format. Verify every field; never trust a package.
use crate::{Direction, Error, Key, MAX_RULES, Policy, Rule, Transport, Zone};
const HEADER: usize = 8;
const RECORD: usize = 32;
pub const MAX_IMAGE: usize = HEADER + RECORD * MAX_RULES;
fn u16le(b: &[u8]) -> u16 {
    u16::from_le_bytes([b[0], b[1]])
}
fn u32le(b: &[u8]) -> u32 {
    u32::from_le_bytes([b[0], b[1], b[2], b[3]])
}
pub fn encode(p: &Policy, out: &mut [u8]) -> Result<usize, Error> {
    let n = HEADER + RECORD * p.len();
    let out = out.get_mut(..n).ok_or(Error::Buffer)?;
    out.fill(0);
    out[..4].copy_from_slice(b"REDZ");
    out[4..6].copy_from_slice(&1u16.to_le_bytes());
    out[6..8].copy_from_slice(&(p.len() as u16).to_le_bytes());
    for (r, b) in p.rules().zip(out[HEADER..].as_chunks_mut::<RECORD>().0) {
        b[0] = r.key.direction as u8;
        b[1] = r.key.transport as u8;
        b[2] = r.key.zone as u8;
        b[4..6].copy_from_slice(&r.key.port.to_le_bytes());
        b[6..8].copy_from_slice(&r.sessions.to_le_bytes());
        b[8..12].copy_from_slice(&r.key.service.to_le_bytes());
        b[12..16].copy_from_slice(&r.key.principal.to_le_bytes());
        b[16..20].copy_from_slice(&r.key.peer.to_le_bytes());
        b[20..24].copy_from_slice(&r.bytes.to_le_bytes());
        b[24..28].copy_from_slice(&r.ms.to_le_bytes());
    }
    Ok(n)
}
pub fn decode(input: &[u8]) -> Result<Policy, Error> {
    if input.len() < HEADER || input.len() > MAX_IMAGE {
        return Err(Error::Limit);
    }
    if &input[..4] != b"REDZ" {
        return Err(Error::Syntax);
    }
    if u16le(&input[4..6]) != 1 {
        return Err(Error::Version);
    }
    let count = usize::from(u16le(&input[6..8]));
    if count > MAX_RULES || input.len() != HEADER + RECORD * count {
        return Err(Error::Limit);
    }
    let mut p = Policy::deny_all();
    let mut previous = None;
    for b in input[HEADER..].as_chunks::<RECORD>().0 {
        if b[3] != 0 || b[28..32] != [0; 4] {
            return Err(Error::NonCanonical);
        }
        let direction = match b[0] {
            1 => Direction::Ingress,
            2 => Direction::Egress,
            _ => return Err(Error::Invalid),
        };
        let transport = match b[1] {
            1 => Transport::Tcp,
            2 => Transport::Udp,
            _ => return Err(Error::Invalid),
        };
        let zone = match b[2] {
            1 => Zone::Lab,
            2 => Zone::Loopback,
            3 => Zone::Lan,
            4 => Zone::Internet,
            _ => return Err(Error::Invalid),
        };
        let key = Key {
            direction,
            transport,
            zone,
            port: u16le(&b[4..6]),
            service: u32le(&b[8..12]),
            principal: u32le(&b[12..16]),
            peer: u32le(&b[16..20]),
        };
        if previous.is_some_and(|k| k >= key) {
            return Err(Error::NonCanonical);
        }
        previous = Some(key);
        p.insert(Rule {
            key,
            sessions: u16le(&b[6..8]),
            bytes: u32le(&b[20..24]),
            ms: u32le(&b[24..28]),
        })?;
    }
    Ok(p)
}
