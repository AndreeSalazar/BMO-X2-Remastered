//! Runtime logical gate. No caller-supplied payload or offset is accepted.
use crate::{
    objects::{Bank, Handle},
    policy::{Class, Onion},
};
use bmo_redz::{Gate, Key, Ticket};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Denied,
    Closed,
    Bounds,
    Object(crate::objects::Error),
    Policy(crate::policy::Error),
    Redz(bmo_redz::Error),
}
impl From<crate::objects::Error> for Error {
    fn from(e: crate::objects::Error) -> Self {
        Self::Object(e)
    }
}
impl From<crate::policy::Error> for Error {
    fn from(e: crate::policy::Error) -> Self {
        Self::Policy(e)
    }
}
impl From<bmo_redz::Error> for Error {
    fn from(e: bmo_redz::Error) -> Self {
        Self::Redz(e)
    }
}
pub struct Session {
    handle: Handle,
    key: Key,
    class: Class,
    ticket: Ticket,
    cursor: usize,
    closed: bool,
}
pub struct Gateway {
    onion: Onion,
    gate: Gate,
    bank: Bank,
}
impl Gateway {
    pub fn new(onion: Onion, epoch: u64, now: u64) -> Result<Self, Error> {
        let gate = Gate::new(onion.admitted()?, epoch, now)?;
        Ok(Self {
            onion,
            gate,
            bank: Bank::new(epoch)?,
        })
    }
    // Authority plane only. No network-supplied label or key accepted.
    pub fn store(&mut self, key: Key, class: Class, bytes: &[u8]) -> Result<Handle, Error> {
        if !self.onion.allowed(key, class) {
            return Err(Error::Denied);
        }
        Ok(self.bank.store(key, class, bytes)?)
    }
    pub fn remove(&mut self, handle: Handle) -> Result<(), Error> {
        Ok(self.bank.remove(handle)?)
    }
    pub fn active(&self) -> usize {
        self.gate.active()
    }
    // 'observed' must be supplied by authenticated IPC, not an untrusted app.
    pub fn open(&mut self, observed: Key, handle: Handle, now: u64) -> Result<Session, Error> {
        let (key, class, _) = self.bank.info(handle)?;
        if key != observed || !self.onion.allowed(key, class) {
            return Err(Error::Denied);
        }
        let ticket = self.gate.open(key, now)?;
        if let Err(e) = self.bank.claim(handle) {
            let _ = self.gate.close(ticket, key, now);
            return Err(e.into());
        }
        Ok(Session {
            handle,
            key,
            class,
            ticket,
            cursor: 0,
            closed: false,
        })
    }
    fn terminate(&mut self, s: &mut Session, now: u64) {
        if !s.closed {
            let _ = self.gate.close(s.ticket, s.key, now);
            s.closed = true;
        }
    }
    pub fn close(&mut self, s: &mut Session, now: u64) {
        self.terminate(s, now);
    }
    // Charge and validate live object before transferring bytes. Cursor
    // advances monotonically; callers cannot resubmit, relabel or replace data.
    pub fn dispatch<T>(
        &mut self,
        s: &mut Session,
        observed: Key,
        size: usize,
        now: u64,
        deliver: impl FnOnce(&[u8]) -> T,
    ) -> Result<T, Error> {
        if s.closed {
            return Err(Error::Closed);
        }
        if observed != s.key {
            return Err(Error::Denied);
        }
        let result = (|| {
            let (key, class, total) = self.bank.info(s.handle)?;
            if key != s.key || class != s.class || !self.onion.allowed(key, class) {
                return Err(Error::Denied);
            }
            let end = s.cursor.checked_add(size).ok_or(Error::Bounds)?;
            if size == 0 || end > total {
                return Err(Error::Bounds);
            }
            let bytes = self.bank.slice(s.handle, s.cursor, size)?;
            self.gate.charge(
                s.ticket,
                key,
                u32::try_from(size).map_err(|_| Error::Bounds)?,
                now,
            )?;
            s.cursor = end;
            if end == total {
                self.gate.close(s.ticket, key, now)?;
                s.closed = true;
            }
            Ok(deliver(bytes))
        })();
        if result.is_err() {
            self.terminate(s, now);
        }
        result
    }
    pub fn revoke(&mut self, epoch: u64) -> Result<(), Error> {
        self.gate.revoke(epoch)?;
        self.bank.revoke_all(epoch)?;
        Ok(())
    }
}
