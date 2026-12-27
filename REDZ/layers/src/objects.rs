//! Fixed immutable buffer registry. Only the future BMO guardian may publish.
//! Copying here binds the label to bytes, not an untrusted pointer or string.
use crate::policy::Class;
use bmo_redz::Key;
pub const SLOT_COUNT: usize = 8;
pub const OBJECT_MAX: usize = 512;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Handle {
    epoch: u64,
    serial: u64,
    slot: u8,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Epoch,
    Full,
    Bounds,
    Stale,
    Exhausted,
    Claimed,
}
#[derive(Clone, Copy)]
struct Entry {
    key: Key,
    class: Class,
    serial: u64,
    claimed: bool,
    len: u16,
    bytes: [u8; OBJECT_MAX],
}
pub struct Bank {
    epoch: u64,
    serial: u64,
    slots: [Option<Entry>; SLOT_COUNT],
}
impl Bank {
    pub fn new(epoch: u64) -> Result<Self, Error> {
        if epoch == 0 {
            return Err(Error::Epoch);
        }
        Ok(Self {
            epoch,
            serial: 0,
            slots: [None; SLOT_COUNT],
        })
    }
    // Authority only. The Key/label comes from a trusted registry.
    pub fn store(&mut self, key: Key, class: Class, data: &[u8]) -> Result<Handle, Error> {
        if data.is_empty() || data.len() > OBJECT_MAX {
            return Err(Error::Bounds);
        }
        let slot = self
            .slots
            .iter()
            .position(Option::is_none)
            .ok_or(Error::Full)?;
        let serial = self.serial.checked_add(1).ok_or(Error::Exhausted)?;
        let mut bytes = [0; OBJECT_MAX];
        bytes[..data.len()].copy_from_slice(data);
        self.slots[slot] = Some(Entry {
            key,
            class,
            serial,
            claimed: false,
            len: data.len() as u16,
            bytes,
        });
        self.serial = serial;
        Ok(Handle {
            epoch: self.epoch,
            serial,
            slot: slot as u8,
        })
    }
    fn entry(&self, h: Handle) -> Result<&Entry, Error> {
        if h.epoch != self.epoch {
            return Err(Error::Stale);
        }
        let e = self
            .slots
            .get(h.slot as usize)
            .and_then(Option::as_ref)
            .ok_or(Error::Stale)?;
        if e.serial != h.serial {
            return Err(Error::Stale);
        }
        Ok(e)
    }
    pub(crate) fn claim(&mut self, h: Handle) -> Result<(), Error> {
        if self.entry(h)?.claimed {
            return Err(Error::Claimed);
        }
        self.slots[h.slot as usize]
            .as_mut()
            .ok_or(Error::Stale)?
            .claimed = true;
        Ok(())
    }
    pub(crate) fn info(&self, h: Handle) -> Result<(Key, Class, usize), Error> {
        let e = self.entry(h)?;
        Ok((e.key, e.class, e.len as usize))
    }
    pub(crate) fn slice(&self, h: Handle, offset: usize, len: usize) -> Result<&[u8], Error> {
        let e = self.entry(h)?;
        let end = offset.checked_add(len).ok_or(Error::Bounds)?;
        if len == 0 || end > e.len as usize {
            return Err(Error::Bounds);
        }
        Ok(&e.bytes[offset..end])
    }
    pub fn remove(&mut self, h: Handle) -> Result<(), Error> {
        self.entry(h)?;
        let pos = h.slot as usize;
        if let Some(e) = self.slots[pos].as_mut() {
            e.bytes.fill(0);
        }
        self.slots[pos] = None;
        Ok(())
    }
    pub fn revoke_all(&mut self, next: u64) -> Result<(), Error> {
        if next <= self.epoch {
            return Err(Error::Epoch);
        }
        for slot in &mut self.slots {
            if let Some(e) = slot.as_mut() {
                e.bytes.fill(0);
            }
            *slot = None;
        }
        self.epoch = next;
        Ok(())
    }
}
