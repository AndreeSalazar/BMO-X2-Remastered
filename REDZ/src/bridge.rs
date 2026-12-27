//! Local Rust adapter for a compiled REDZ policy (HOST model).
//! The actual BMO trust boundary is the service IPC, not this Rust type.
use crate::{Error, Gate, Key, Policy, Ticket, admit, decode};

/// Does not carry a BMO handle and must not be serialized to the network.
pub struct Session {
    ticket: Ticket,
    key: Key,
}
pub struct RustBridge {
    gate: Gate,
}
impl RustBridge {
    /// ceiling and clock are supplied by independently trusted local policy.
    /// Image content is a request, not a grant.
    pub fn load(image: &[u8], ceiling: &Policy, epoch: u64, now: u64) -> Result<Self, Error> {
        let requested = decode(image)?;
        let admitted = admit(&requested, ceiling)?;
        Ok(Self {
            gate: Gate::new(admitted, epoch, now)?,
        })
    }
    pub fn open(&mut self, observed: Key, now: u64) -> Result<Session, Error> {
        Ok(Session {
            ticket: self.gate.open(observed, now)?,
            key: observed,
        })
    }
    /// The adapter calls this only with context from an authenticated local
    /// registry and bounded payload owned by the transport. Failed application
    /// processing is still charged; no refund or authority escalation.
    pub fn dispatch<T>(
        &mut self,
        session: &Session,
        observed: Key,
        payload: &[u8],
        now: u64,
        handler: impl FnOnce(&[u8]) -> T,
    ) -> Result<T, Error> {
        if session.key != observed {
            return Err(Error::Ticket);
        }
        let count = u32::try_from(payload.len()).map_err(|_| Error::Limit)?;
        self.gate.charge(session.ticket, observed, count, now)?;
        Ok(handler(payload))
    }
    pub fn close(&mut self, session: &Session, observed: Key, now: u64) -> Result<(), Error> {
        if session.key != observed {
            return Err(Error::Ticket);
        }
        self.gate.close(session.ticket, observed, now)
    }
    pub fn revoke(&mut self, new_epoch: u64) -> Result<(), Error> {
        self.gate.revoke(new_epoch)
    }
    pub fn active(&self) -> usize {
        self.gate.active()
    }
    /// Only the local authority can re-admit a new image, after resource drain.
    /// The HOST library does not attest actual transport or hardware drain.
    pub fn activate(
        &mut self,
        image: &[u8],
        ceiling: &Policy,
        new_epoch: u64,
        now: u64,
    ) -> Result<(), Error> {
        let requested = decode(image)?;
        let admitted = admit(&requested, ceiling)?;
        self.gate.activate(admitted, new_epoch, now)
    }
}
