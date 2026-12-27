//! HOST-only bounded quota model. No network, DMA, or INVOKE authority.
use crate::{AdmittedPolicy, Error, Key, MAX_LIVE};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Ticket {
    epoch: u64,
    serial: u64,
    slot: u8,
}
#[derive(Clone, Copy, Debug)]
struct Session {
    key: Key,
    serial: u64,
    remaining: u32,
    expiry: u64,
}
pub struct Gate {
    policy: Option<AdmittedPolicy>,
    epoch: u64,
    serial: u64,
    now: u64,
    sessions: [Option<Session>; MAX_LIVE],
}
impl Gate {
    pub fn new(policy: AdmittedPolicy, epoch: u64, now: u64) -> Result<Self, Error> {
        if epoch == 0 {
            return Err(Error::Epoch);
        }
        Ok(Self {
            policy: Some(policy),
            epoch,
            serial: 0,
            now,
            sessions: [None; MAX_LIVE],
        })
    }
    pub fn active(&self) -> usize {
        self.sessions.iter().flatten().count()
    }
    /// Trusted monotonic clock only; time rollback fails without mutation.
    pub fn advance(&mut self, now: u64) -> Result<(), Error> {
        if now < self.now {
            return Err(Error::Clock);
        }
        self.now = now;
        for s in &mut self.sessions {
            if s.is_some_and(|s| now >= s.expiry) {
                *s = None;
            }
        }
        Ok(())
    }
    pub fn open(&mut self, key: Key, now: u64) -> Result<Ticket, Error> {
        self.advance(now)?;
        let rule = self
            .policy
            .as_ref()
            .and_then(|p| p.rule(key))
            .ok_or(Error::Denied)?;
        if self
            .sessions
            .iter()
            .flatten()
            .filter(|s| s.key == key)
            .count()
            >= usize::from(rule.sessions)
        {
            return Err(Error::Limit);
        }
        let slot = self
            .sessions
            .iter()
            .position(Option::is_none)
            .ok_or(Error::Limit)?;
        let expiry = now
            .checked_add(u64::from(rule.ms))
            .ok_or(Error::Exhausted)?;
        let serial = self.serial.checked_add(1).ok_or(Error::Exhausted)?;
        self.serial = serial;
        self.sessions[slot] = Some(Session {
            key,
            serial,
            remaining: rule.bytes,
            expiry,
        });
        Ok(Ticket {
            epoch: self.epoch,
            serial,
            slot: slot as u8,
        })
    }
    fn find(&mut self, ticket: Ticket, key: Key, now: u64) -> Result<&mut Session, Error> {
        // Check identity before expiring the table so a stale ticket cannot access a new slot.
        if now < self.now {
            return Err(Error::Clock);
        }
        if self.policy.is_none() || ticket.epoch != self.epoch {
            return Err(Error::Epoch);
        }
        let s = self
            .sessions
            .get(usize::from(ticket.slot))
            .and_then(|s| *s)
            .ok_or(Error::Ticket)?;
        if s.serial != ticket.serial || s.key != key {
            return Err(Error::Ticket);
        }
        self.advance(now)?;
        if now >= s.expiry {
            return Err(Error::Expired);
        }
        self.sessions[usize::from(ticket.slot)]
            .as_mut()
            .ok_or(Error::Ticket)
    }
    pub fn charge(&mut self, ticket: Ticket, key: Key, bytes: u32, now: u64) -> Result<u32, Error> {
        if bytes == 0 {
            return Err(Error::Invalid);
        }
        let s = self.find(ticket, key, now)?;
        if bytes > s.remaining {
            return Err(Error::Limit);
        }
        s.remaining -= bytes;
        Ok(s.remaining)
    }
    pub fn close(&mut self, ticket: Ticket, key: Key, now: u64) -> Result<(), Error> {
        self.find(ticket, key, now)?;
        self.sessions[usize::from(ticket.slot)] = None;
        Ok(())
    }
    /// Logical authorization withdrawn immediately. No claim of transport drain.
    pub fn revoke(&mut self, new_epoch: u64) -> Result<(), Error> {
        if new_epoch <= self.epoch {
            return Err(Error::Epoch);
        }
        self.policy = None;
        self.epoch = new_epoch;
        self.sessions.fill(None);
        Ok(())
    }
    /// New generation after revoke. Caller must prove actual resource teardown
    /// before eventual integration; HOST model cannot grant hardware.
    pub fn activate(
        &mut self,
        policy: AdmittedPolicy,
        new_epoch: u64,
        now: u64,
    ) -> Result<(), Error> {
        if self.policy.is_some() || new_epoch <= self.epoch {
            return Err(Error::Epoch);
        }
        self.advance(now)?;
        self.policy = Some(policy);
        self.epoch = new_epoch;
        Ok(())
    }
}
