//! Fixed one-word REDZ control contract. The real IPC receiver must supply
//! the observed endpoint from its capability, never from the request word.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{Policy, Transport};
use bmo_redz_profiles::{Actor, Data, Decision, Entry, Registry, Request};

pub const VERSION: u8 = 1;
pub const NO_SLOT: u8 = 255;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum Op {
    Status = 1,
    Allow = 2,
    Block = 3,
    Revoke = 4,
    Probe = 5,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Message {
    pub op: Op,
    pub slot: u8,
    pub sequence: u16,
    pub epoch: u32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Version,
    Operation,
    Shape,
    Endpoint,
    Sequence,
    Stale,
    Role,
    Slot,
    Exhausted,
}
impl Message {
    pub fn encode(self) -> u64 {
        (u64::from(VERSION) << 60)
            | ((self.op as u64) << 56)
            | (u64::from(self.slot) << 48)
            | (u64::from(self.sequence) << 32)
            | u64::from(self.epoch)
    }
    pub fn decode(word: u64) -> Result<Self, Error> {
        if word >> 60 != u64::from(VERSION) {
            return Err(Error::Version);
        }
        let op = match (word >> 56) & 15 {
            1 => Op::Status,
            2 => Op::Allow,
            3 => Op::Block,
            4 => Op::Revoke,
            5 => Op::Probe,
            _ => return Err(Error::Operation),
        };
        let slot = (word >> 48) as u8;
        let sequence = (word >> 32) as u16;
        let epoch = word as u32;
        if sequence == 0
            || epoch == 0
            || match op {
                Op::Status | Op::Revoke => slot != NO_SLOT,
                _ => slot == NO_SLOT,
            }
        {
            return Err(Error::Shape);
        }
        Ok(Self {
            op,
            slot,
            sequence,
            epoch,
        })
    }
}

/// Endpoint identity MUST be established outside the data word by authenticated
/// IPC. These numbers are only local labels in HOST and isolated CPL3 fixtures.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Endpoint {
    pub channel: u64,
    pub generation: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Role {
    Owner,
    Browser,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Observed {
    pub endpoint: Endpoint,
    pub data: Data,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    Status,
    Policy(Decision),
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Reply {
    pub sequence: u16,
    pub epoch: u32,
    pub result: Outcome,
    pub approved: u16,
}
impl Reply {
    /// Fixed, typed response, no raw hostname, secret or machine address.
    pub fn word(self) -> u64 {
        let code = match self.result {
            Outcome::Status => 0,
            Outcome::Policy(d) => match d {
                Decision::AwaitRelay => 1,
                Decision::UnknownHost => 2,
                Decision::InvalidHost => 3,
                Decision::NoPermission => 4,
                Decision::WrongContext => 5,
                Decision::WrongPurpose => 6,
                Decision::PrivateData => 7,
                Decision::WrongTransport => 8,
                Decision::Stale => 9,
                Decision::OwnerOnly => 10,
                Decision::ApprovedLocal => 11,
                Decision::RevokedLocal => 12,
                Decision::AlreadySet => 13,
                Decision::Exhausted => 14,
            },
        };
        (u64::from(VERSION) << 60)
            | ((code as u64) << 56)
            | (u64::from(self.approved & 0xff) << 48)
            | (u64::from(self.sequence) << 32)
            | u64::from(self.epoch)
    }
    pub fn decode(word: u64) -> Result<Self, Error> {
        if word >> 60 != u64::from(VERSION) {
            return Err(Error::Version);
        }
        let result = match (word >> 56) & 15 {
            0 => Outcome::Status,
            1 => Outcome::Policy(Decision::AwaitRelay),
            2 => Outcome::Policy(Decision::UnknownHost),
            3 => Outcome::Policy(Decision::InvalidHost),
            4 => Outcome::Policy(Decision::NoPermission),
            5 => Outcome::Policy(Decision::WrongContext),
            6 => Outcome::Policy(Decision::WrongPurpose),
            7 => Outcome::Policy(Decision::PrivateData),
            8 => Outcome::Policy(Decision::WrongTransport),
            9 => Outcome::Policy(Decision::Stale),
            10 => Outcome::Policy(Decision::OwnerOnly),
            11 => Outcome::Policy(Decision::ApprovedLocal),
            12 => Outcome::Policy(Decision::RevokedLocal),
            13 => Outcome::Policy(Decision::AlreadySet),
            14 => Outcome::Policy(Decision::Exhausted),
            _ => return Err(Error::Operation),
        };
        let sequence = (word >> 32) as u16;
        let epoch = word as u32;
        if sequence == 0 || epoch == 0 {
            return Err(Error::Shape);
        }
        Ok(Self {
            sequence,
            epoch,
            result,
            approved: u16::from((word >> 48) as u8),
        })
    }
}
#[derive(Clone, Copy)]
struct Peer {
    endpoint: Endpoint,
    last: u16,
    role: Role,
}
pub struct Service<'a> {
    registry: Registry<'a>,
    entries: &'a [Entry<'a>],
    owner: u64,
    browser: u32,
    peers: [Peer; 2],
    rejected: u64,
}
impl<'a> Service<'a> {
    pub fn new(
        owner: u64,
        browser: u32,
        owner_link: Endpoint,
        browser_link: Endpoint,
        entries: &'a [Entry<'a>],
    ) -> Result<Self, Error> {
        if owner == 0
            || browser == 0
            || owner_link.channel == 0
            || browser_link.channel == 0
            || owner_link.generation == 0
            || browser_link.generation == 0
            || owner_link.channel == browser_link.channel
            || entries.len() > 8
            || entries.iter().any(|e| e.rule.key.principal != browser)
        {
            return Err(Error::Endpoint);
        }
        let registry = Registry::new(owner, entries).map_err(|_| Error::Slot)?;
        Ok(Self {
            registry,
            entries,
            owner,
            browser,
            peers: [
                Peer {
                    endpoint: owner_link,
                    last: 0,
                    role: Role::Owner,
                },
                Peer {
                    endpoint: browser_link,
                    last: 0,
                    role: Role::Browser,
                },
            ],
            rejected: 0,
        })
    }
    pub fn epoch(&self) -> u64 {
        self.registry.epoch()
    }
    pub fn rejected(&self) -> u64 {
        self.rejected
    }
    pub fn registry(&self) -> &Registry<'a> {
        &self.registry
    }
    fn check(&self, observed: Observed, word: u64) -> Result<(usize, Message), Error> {
        let id = self
            .peers
            .iter()
            .position(|p| p.endpoint == observed.endpoint)
            .ok_or(Error::Endpoint)?;
        let msg = Message::decode(word)?;
        let peer = self.peers[id];
        if peer.last == u16::MAX {
            return Err(Error::Exhausted);
        }
        if msg.sequence != peer.last + 1 {
            return Err(Error::Sequence);
        }
        if msg.op != Op::Status && u64::from(msg.epoch) != self.registry.epoch() {
            return Err(Error::Stale);
        }
        if self.registry.epoch() >= u64::from(u32::MAX) {
            return Err(Error::Exhausted);
        }
        if !matches!(
            (peer.role, msg.op),
            (Role::Owner, Op::Status | Op::Allow | Op::Block | Op::Revoke)
                | (Role::Browser, Op::Probe)
        ) {
            return Err(Error::Role);
        }
        if !matches!(msg.op, Op::Status | Op::Revoke) && usize::from(msg.slot) >= self.entries.len()
        {
            return Err(Error::Slot);
        }
        Ok((id, msg))
    }
    /// In a real adapter the caller is the authenticated IPC receiver. Never
    /// fabricate Observed from word fields, a network header, or a client PID.
    pub fn dispatch(&mut self, observed: Observed, word: u64) -> Result<Reply, Error> {
        let (id, msg) = match self.check(observed, word) {
            Ok(v) => v,
            Err(e) => {
                self.rejected = self.rejected.saturating_add(1);
                return Err(e);
            }
        };
        self.peers[id].last = msg.sequence;
        let result = match msg.op {
            Op::Status => Outcome::Status,
            Op::Revoke => Outcome::Policy(self.registry.revoke_all(Actor::Owner(self.owner))),
            Op::Allow | Op::Block => {
                let entry = &self.entries[usize::from(msg.slot)];
                Outcome::Policy(self.registry.set(
                    Actor::Owner(self.owner),
                    entry.profile,
                    entry.host,
                    msg.op == Op::Allow,
                ))
            }
            Op::Probe => {
                let entry = &self.entries[usize::from(msg.slot)];
                Outcome::Policy(self.registry.preflight(
                    Actor::Browser(self.browser),
                    Request {
                        profile: entry.profile,
                        host: entry.host,
                        purpose: entry.purpose,
                        data: observed.data,
                        https: true,
                        port: 443,
                        transport: Transport::Tcp,
                        epoch: u64::from(msg.epoch),
                    },
                ))
            }
        };
        let mut approved = 0u16;
        if self.peers[id].role == Role::Owner {
            for (i, (_, yes)) in self.registry.entries().enumerate() {
                if yes {
                    approved |= 1 << i;
                }
            }
        }
        Ok(Reply {
            sequence: msg.sequence,
            epoch: self.registry.epoch() as u32,
            result,
            approved,
        })
    }
    /// For the local authority only; the independent transport ceiling,
    /// RouteGuard, authenticated relay and TLS must still be checked.
    pub fn requested_policy(&self, observed: Endpoint) -> Result<Policy, Error> {
        if observed != self.peers[0].endpoint {
            return Err(Error::Role);
        }
        self.registry
            .requested_policy(Actor::Owner(self.owner))
            .map_err(|_| Error::Role)
    }
}
