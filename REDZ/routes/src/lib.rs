//! A deny-only relay path guard, not a VPN, Tor or an IP masking engine.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{Direction, Key, Transport};
use bmo_redz_layers::policy::{Class, Onion};
use core::net::IpAddr;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Endpoint {
    pub address: IpAddr,
    pub port: u16,
    pub transport: Transport,
}
impl Endpoint {
    fn unicast(self) -> bool {
        self.port != 0
            && match self.address {
                IpAddr::V4(v) => !v.is_unspecified() && !v.is_multicast() && !v.is_broadcast(),
                IpAddr::V6(v) => {
                    !v.is_unspecified() && !v.is_multicast() && v.to_ipv4_mapped().is_none()
                }
            }
    }
    // Conservative rejection only, not a routing or ownership attestation.
    fn not_obviously_local(self) -> bool {
        self.unicast()
            && match self.address {
                IpAddr::V4(v) => {
                    !v.is_private()
                        && !v.is_loopback()
                        && !v.is_link_local()
                        && !v.is_documentation()
                        && (v.octets()[0] >= 1 && v.octets()[0] < 224)
                        && !(v.octets()[0] == 100 && (64..=127).contains(&v.octets()[1]))
                        && !(v.octets()[0] == 198 && (18..=19).contains(&v.octets()[1]))
                }
                IpAddr::V6(v) => {
                    v.segments()[0] & 0xe000 == 0x2000
                        && !v.is_loopback()
                        && !v.is_unique_local()
                        && !v.is_unicast_link_local()
                        && !(v.segments()[0] == 0x2001 && v.segments()[1] == 0xdb8)
                }
            }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scope {
    Lab,
    RemoteOnly,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    LabRelay,
    LocalRelay,
    RemoteRelay,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct OwnerRoute {
    pub scope: Scope,
    pub target: Key,
    pub class: Class,
    pub relay_id: u32,
    pub endpoint: Endpoint,
    pub attempts: u8,
    pub ms: u32,
}
// Inputs from a future trusted guardian, NEVER evidence from a packet.
// Lab evidence is not production remote egress verification.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Attestation {
    pub id: u32,
    pub generation: u64,
    pub kind: Kind,
    pub endpoint: Endpoint,
    pub identity_verified: bool,
    pub distinct_remote_egress: bool,
    pub inner_tcp: bool,
    pub inner_udp: bool,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ObservedLink {
    pub id: u32,
    pub generation: u64,
    pub endpoint: Endpoint,
    pub healthy: bool,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Policy,
    Invalid,
    Unverified,
    LocalRelay,
    Protocol,
    Scope,
    Clock,
    Expired,
    Blocked,
    Busy,
    Attempts,
    Ticket,
    Path,
}
#[derive(Debug, PartialEq, Eq)]
pub struct Ticket {
    generation: u64,
    serial: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Ready,
    Bound,
    Blocked,
}
pub struct RouteGuard {
    policy: OwnerRoute,
    relay: Attestation,
    state: State,
    now: u64,
    expires: u64,
    serial: u64,
    attempts: u8,
    active: Option<u64>,
    dialed: bool,
}
impl RouteGuard {
    // The trusted guardian and owner establish the route. A network
    // client cannot construct a real attestation through this API boundary.
    pub fn new(
        owner: OwnerRoute,
        relay: Attestation,
        onion: &Onion,
        now: u64,
    ) -> Result<Self, Error> {
        if owner.target.direction != Direction::Egress || !onion.allowed(owner.target, owner.class)
        {
            return Err(Error::Policy);
        }
        let rule = onion.rule(owner.target).ok_or(Error::Policy)?;
        if owner.relay_id == 0
            || relay.generation == 0
            || owner.relay_id != relay.id
            || owner.endpoint != relay.endpoint
            || !relay.endpoint.unicast()
            || owner.attempts == 0
            || owner.attempts > 3
            || owner.ms == 0
            || owner.ms > rule.ms
        {
            return Err(Error::Invalid);
        }
        if relay.kind == Kind::LocalRelay {
            return Err(Error::LocalRelay);
        }
        if !relay.identity_verified {
            return Err(Error::Unverified);
        }
        match owner.scope {
            Scope::Lab if relay.kind == Kind::LabRelay && !relay.distinct_remote_egress => {}
            Scope::RemoteOnly
                if relay.kind == Kind::RemoteRelay
                    && relay.distinct_remote_egress
                    && relay.endpoint.not_obviously_local() => {}
            _ => return Err(Error::Scope),
        }
        if (owner.target.transport == Transport::Tcp && !relay.inner_tcp)
            || (owner.target.transport == Transport::Udp && !relay.inner_udp)
        {
            return Err(Error::Protocol);
        }
        let expires = now.checked_add(u64::from(owner.ms)).ok_or(Error::Invalid)?;
        Ok(Self {
            policy: owner,
            relay,
            state: State::Ready,
            now,
            expires,
            serial: 0,
            attempts: 0,
            active: None,
            dialed: false,
        })
    }
    pub fn state(&self) -> State {
        self.state
    }
    pub fn attempts(&self) -> u8 {
        self.attempts
    }
    pub fn is_lab(&self) -> bool {
        self.policy.scope == Scope::Lab
    }
    fn block(&mut self) {
        self.state = State::Blocked;
        self.active = None;
        self.dialed = false;
    }
    fn time(&mut self, now: u64) -> Result<(), Error> {
        if self.state == State::Blocked {
            return Err(Error::Blocked);
        }
        if now < self.now {
            self.block();
            return Err(Error::Clock);
        }
        self.now = now;
        if now >= self.expires {
            self.block();
            return Err(Error::Expired);
        }
        Ok(())
    }
    fn identity(&self, target: Key, class: Class) -> Result<(), Error> {
        if target != self.policy.target || class != self.policy.class {
            return Err(Error::Policy);
        }
        Ok(())
    }
    pub fn open(&mut self, target: Key, class: Class, now: u64) -> Result<Ticket, Error> {
        self.identity(target, class)?;
        self.time(now)?;
        if self.active.is_some() {
            return Err(Error::Busy);
        }
        if self.attempts >= self.policy.attempts {
            self.block();
            return Err(Error::Attempts);
        }
        self.attempts += 1;
        self.serial = self.serial.checked_add(1).ok_or(Error::Invalid)?;
        self.active = Some(self.serial);
        self.dialed = false;
        self.state = State::Bound;
        Ok(Ticket {
            generation: self.relay.generation,
            serial: self.serial,
        })
    }
    fn live_ticket(&self, t: &Ticket) -> Result<(), Error> {
        if t.generation != self.relay.generation || self.active != Some(t.serial) {
            return Err(Error::Ticket);
        }
        Ok(())
    }
    // No direct destination address ever supplied to transport. Only the
    // owner-pinned *outer* endpoint can reach a dial callback.
    pub fn dial<T, E>(
        &mut self,
        t: &Ticket,
        target: Key,
        class: Class,
        now: u64,
        connect: impl FnOnce(Endpoint) -> Result<T, E>,
    ) -> Result<T, Error> {
        self.identity(target, class)?;
        self.time(now)?;
        self.live_ticket(t)?;
        if self.dialed {
            return Err(Error::Ticket);
        }
        self.dialed = true;
        match connect(self.relay.endpoint) {
            Ok(v) => Ok(v),
            Err(_) => {
                self.block();
                Err(Error::Blocked)
            }
        }
    }
    // Before each outbound publication, the actual path must match exactly.
    // The trusted transport supplies the observed link, not the application.
    pub fn check(
        &mut self,
        t: &Ticket,
        target: Key,
        class: Class,
        link: ObservedLink,
        now: u64,
    ) -> Result<(), Error> {
        self.identity(target, class)?;
        self.time(now)?;
        self.live_ticket(t)?;
        if !self.dialed {
            return Err(Error::Path);
        }
        if link.id != self.relay.id
            || link.generation != self.relay.generation
            || link.endpoint != self.relay.endpoint
        {
            return Err(Error::Path);
        }
        if !link.healthy {
            self.block();
            return Err(Error::Blocked);
        }
        Ok(())
    }
    pub fn lost(&mut self, t: &Ticket, now: u64) -> Result<(), Error> {
        self.time(now)?;
        self.live_ticket(t)?;
        self.block();
        Ok(())
    }
    pub fn close(&mut self, t: &Ticket, now: u64) -> Result<(), Error> {
        self.time(now)?;
        self.live_ticket(t)?;
        self.active = None;
        self.dialed = false;
        self.state = State::Ready;
        Ok(())
    }
    // There is intentionally no automatic fallback, migration or reopen after
    // Blocked. Only a separate owner/guardian decision can create a new guard.
}
