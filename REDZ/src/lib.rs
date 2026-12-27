//! REDZ 0.1: local declarative network policy for BMO. HOST model only.
#![no_std]
#![forbid(unsafe_code)]

mod binary;
mod bridge;
mod compiler;
mod gate;
pub use binary::{MAX_IMAGE, decode, encode};
pub use bridge::{RustBridge, Session};
pub use compiler::{CompileError, compile};
pub use gate::{Gate, Ticket};

pub const MAX_RULES: usize = 64;
pub const MAX_LIVE: usize = 32;
pub const MAX_SESSIONS_PER_RULE: u16 = 8;
pub const MAX_BYTES_PER_SESSION: u32 = 1_048_576;
pub const MAX_MS: u32 = 60_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Syntax,
    Version,
    Limit,
    Duplicate,
    Invalid,
    NonCanonical,
    Buffer,
    Denied,
    Clock,
    Epoch,
    Ticket,
    Exhausted,
    Expired,
}
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Direction {
    Ingress = 1,
    Egress = 2,
}
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Transport {
    Tcp = 1,
    Udp = 2,
}
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Zone {
    Lab = 1,
    Loopback = 2,
    Lan = 3,
    Internet = 4,
}

/// IDs resolved by an external, trusted local service, never by network data.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Key {
    pub direction: Direction,
    pub transport: Transport,
    pub zone: Zone,
    pub port: u16,
    pub service: u32,
    pub principal: u32,
    pub peer: u32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rule {
    pub key: Key,
    pub sessions: u16,
    pub bytes: u32,
    pub ms: u32,
}
impl Rule {
    pub fn validate(self) -> Result<(), Error> {
        if self.key.port == 0
            || self.key.service == 0
            || self.key.principal == 0
            || self.key.peer == 0
        {
            return Err(Error::Invalid);
        }
        if self.sessions == 0
            || self.sessions > MAX_SESSIONS_PER_RULE
            || self.bytes == 0
            || self.bytes > MAX_BYTES_PER_SESSION
            || self.ms == 0
            || self.ms > MAX_MS
        {
            return Err(Error::Limit);
        }
        Ok(())
    }
    fn within(self, grant: Self) -> bool {
        self.key == grant.key
            && self.sessions <= grant.sessions
            && self.bytes <= grant.bytes
            && self.ms <= grant.ms
    }
}

// Canonically ordered, fixed-size table; no heap or unbounded allocation.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Policy {
    rules: [Option<Rule>; MAX_RULES],
    len: usize,
}
impl Default for Policy {
    fn default() -> Self {
        Self::deny_all()
    }
}
impl Policy {
    pub const fn deny_all() -> Self {
        Self {
            rules: [None; MAX_RULES],
            len: 0,
        }
    }
    pub fn len(&self) -> usize {
        self.len
    }
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }
    pub fn rules(&self) -> impl Iterator<Item = Rule> + '_ {
        self.rules[..self.len].iter().copied().flatten()
    }
    pub fn lookup(&self, key: Key) -> Option<Rule> {
        self.rules[..self.len]
            .binary_search_by_key(&Some(key), |r| r.map(|rule| rule.key))
            .ok()
            .and_then(|i| self.rules[i])
    }
    pub fn insert(&mut self, rule: Rule) -> Result<(), Error> {
        rule.validate()?;
        let i = match self.rules[..self.len]
            .binary_search_by_key(&Some(rule.key), |r| r.map(|item| item.key))
        {
            Ok(_) => return Err(Error::Duplicate),
            Err(i) => i,
        };
        if self.len == MAX_RULES {
            return Err(Error::Limit);
        }
        for j in (i..self.len).rev() {
            self.rules[j + 1] = self.rules[j];
        }
        self.rules[i] = Some(rule);
        self.len += 1;
        Ok(())
    }
}

/// Verifier result, not a BMO capability. Only a trusted policy service may
/// supply the authority ceiling. A package never chooses its own ceiling.
#[derive(Clone, Debug)]
pub struct AdmittedPolicy(Policy);
impl AdmittedPolicy {
    pub fn rule(&self, key: Key) -> Option<Rule> {
        self.0.lookup(key)
    }
    pub fn len(&self) -> usize {
        self.0.len()
    }
    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
}
pub fn admit(request: &Policy, ceiling: &Policy) -> Result<AdmittedPolicy, Error> {
    for r in request.rules() {
        if !ceiling.lookup(r.key).is_some_and(|g| r.within(g)) {
            return Err(Error::Denied);
        }
    }
    Ok(AdmittedPolicy(request.clone()))
}
