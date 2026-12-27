//! Typed REDZ command protocol for future BMO terminal, no OS sockets.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::policy::{Class, Envelope, Layer, Onion, Role};
use bmo_redz_routes::{
    Attestation, Endpoint, ObservedLink, OwnerRoute, RouteGuard, Scope, State, Ticket,
};

pub const HOST: &[u8] = b"www.youtube.com";
pub const AUTHORITY: &[u8] = b"www.youtube.com:443";
pub const URL: &str = "https://www.youtube.com/";
pub const ALIAS: &str = "youtube";
pub const MAX_COMMAND: usize = 96;
const KEY: Key = Key {
    direction: Direction::Egress,
    transport: Transport::Tcp,
    zone: Zone::Internet,
    port: 443,
    service: 8,
    principal: 42,
    peer: 43,
};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Command {
    View,
    Status,
    Allow,
    Block,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Origin {
    Owner(u64),
    Guardian(u64),
    TlsVerifier(u64),
    Network,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Blocked,
    WaitingRelay,
    Ready,
    Handshake,
    Verified,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Syntax,
    Origin,
    Site,
    Blocked,
    Stale,
    Route(bmo_redz_routes::Error),
    Tls,
    Busy,
    Exhausted,
}
impl From<bmo_redz_routes::Error> for Error {
    fn from(e: bmo_redz_routes::Error) -> Self {
        Self::Route(e)
    }
}
pub fn parse(input: &[u8]) -> Result<Command, Error> {
    if input.is_empty()
        || input.len() > MAX_COMMAND
        || input.iter().any(|b| !(0x20..=0x7e).contains(b))
    {
        return Err(Error::Syntax);
    }
    let mut words = input.split(|b| *b == b' ').filter(|s| !s.is_empty());
    if words.next() != Some(b"redz") {
        return Err(Error::Syntax);
    }
    let command = match words.next() {
        Some(b"ver") => Command::View,
        Some(b"estado") => Command::Status,
        Some(b"permitir") => Command::Allow,
        Some(b"bloquear") => Command::Block,
        _ => return Err(Error::Syntax),
    };
    if words.next() != Some(ALIAS.as_bytes()) || words.next().is_some() {
        return Err(Error::Site);
    }
    Ok(command)
}
// Adapter for the existing UTF-16-like text field, only committed ASCII cells.
pub fn parse_cells(cells: &[u16]) -> Result<Command, Error> {
    if cells.len() > MAX_COMMAND {
        return Err(Error::Syntax);
    }
    let mut data = [0u8; MAX_COMMAND];
    for (i, c) in cells.iter().enumerate() {
        data[i] = u8::try_from(*c).map_err(|_| Error::Syntax)?;
    }
    parse(&data[..cells.len()])
}
// Verify an already parsed origin. Reject URL ambiguity, userinfo, suffixes,
// direct IPs, Unicode, percent-encoding, and other ports/schemes.
pub fn exact_origin(scheme: &[u8], host: &[u8], port: u16) -> bool {
    scheme == b"https" && host == HOST && port == 443
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Reply {
    pub status: Status,
    pub epoch: u64,
    pub display_url: &'static str,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Lease {
    epoch: u64,
    serial: u64,
}
struct Active {
    lease: Lease,
    ticket: Ticket,
    tls: bool,
}
pub struct Console {
    owner: u64,
    guardian: u64,
    tls_verifier: u64,
    epoch: u64,
    serial: u64,
    approved: bool,
    route: Option<RouteGuard>,
    active: Option<Active>,
    route_used: bool,
}
impl Console {
    // These IDs are assigned by authenticated BMO IPC in the eventual live
    // integration. In this fixture they are local labels, not authentication.
    pub fn new(owner: u64, guardian: u64, tls_verifier: u64) -> Result<Self, Error> {
        if owner == 0
            || guardian == 0
            || tls_verifier == 0
            || owner == guardian
            || owner == tls_verifier
            || guardian == tls_verifier
        {
            return Err(Error::Origin);
        }
        Ok(Self {
            owner,
            guardian,
            tls_verifier,
            epoch: 1,
            serial: 0,
            approved: false,
            route: None,
            active: None,
            route_used: false,
        })
    }
    pub fn status(&self) -> Status {
        if !self.approved {
            return Status::Blocked;
        }
        if let Some(a) = &self.active {
            return if a.tls {
                Status::Verified
            } else {
                Status::Handshake
            };
        }
        if self
            .route
            .as_ref()
            .is_some_and(|r| r.state() == State::Ready)
        {
            Status::Ready
        } else {
            Status::WaitingRelay
        }
    }
    pub fn epoch(&self) -> u64 {
        self.epoch
    }
    fn reset_authority(&mut self, approved: bool) -> Result<(), Error> {
        self.epoch = self.epoch.checked_add(1).ok_or(Error::Exhausted)?;
        self.approved = approved;
        self.route = None;
        self.active = None;
        self.route_used = false;
        Ok(())
    }
    pub fn execute(&mut self, actor: Origin, c: Command) -> Result<Reply, Error> {
        if actor != Origin::Owner(self.owner) {
            return Err(Error::Origin);
        }
        match c {
            Command::Allow if !self.approved => self.reset_authority(true)?,
            Command::Block if self.approved => self.reset_authority(false)?,
            _ => {}
        }
        Ok(Reply {
            status: self.status(),
            epoch: self.epoch,
            display_url: URL,
        })
    }
    pub fn attach_route(
        &mut self,
        actor: Origin,
        epoch: u64,
        owner_route: OwnerRoute,
        relay: Attestation,
        now: u64,
    ) -> Result<(), Error> {
        if actor != Origin::Guardian(self.guardian) {
            return Err(Error::Origin);
        }
        if !self.approved {
            return Err(Error::Blocked);
        }
        if epoch != self.epoch {
            return Err(Error::Stale);
        }
        if self.route_used || self.active.is_some() {
            return Err(Error::Busy);
        }
        if owner_route.target != KEY
            || owner_route.scope != Scope::RemoteOnly
            || owner_route.class != Class::OpaqueTls
        {
            return Err(Error::Site);
        }
        let mut p = Policy::deny_all();
        p.insert(Rule {
            key: KEY,
            sessions: 1,
            bytes: 1048576,
            ms: 60000,
        })
        .map_err(|_| Error::Site)?;
        let root = Envelope::new(p, Class::OpaqueTls.bit(), Class::OpaqueTls.bit())
            .map_err(|_| Error::Site)?;
        let roles = [
            Role::Identity,
            Role::Application,
            Role::Object,
            Role::Destination,
            Role::Protocol,
            Role::Budget,
        ];
        let layers = core::array::from_fn(|i| Layer {
            role: roles[i],
            ceiling: root.clone(),
        });
        let onion = Onion::compose(&root, &layers).map_err(|_| Error::Site)?;
        self.route = Some(RouteGuard::new(owner_route, relay, &onion, now)?);
        self.route_used = true;
        Ok(())
    }
    // Hostname authorization allows a TLS handshake, not application bytes.
    // A transport callback is invoked only for the pinned remote relay.
    pub fn begin<T, E>(
        &mut self,
        actor: Origin,
        scheme: &[u8],
        host: &[u8],
        port: u16,
        now: u64,
        dial: impl FnOnce(Endpoint) -> Result<T, E>,
    ) -> Result<(Lease, T), Error> {
        if actor != Origin::Guardian(self.guardian) {
            return Err(Error::Origin);
        }
        if !exact_origin(scheme, host, port) {
            return Err(Error::Site);
        }
        if !self.approved {
            return Err(Error::Blocked);
        }
        if self.active.is_some() {
            return Err(Error::Busy);
        }
        let route = self.route.as_mut().ok_or(Error::Blocked)?;
        let ticket = route.open(KEY, Class::OpaqueTls, now)?;
        let serial = self.serial.checked_add(1).ok_or(Error::Exhausted)?;
        let result = route.dial(&ticket, KEY, Class::OpaqueTls, now, dial)?;
        self.serial = serial;
        let lease = Lease {
            epoch: self.epoch,
            serial,
        };
        self.active = Some(Active {
            lease,
            ticket,
            tls: false,
        });
        Ok((lease, result))
    }
    // Evidence from a verified TLS endpoint only, not from untrusted DNS,
    // a name string in the request, or a certificate presented by a website.
    pub fn confirm_tls(
        &mut self,
        actor: Origin,
        lease: Lease,
        verified_host: &[u8],
        chain_valid: bool,
        time_valid: bool,
    ) -> Result<(), Error> {
        if actor != Origin::TlsVerifier(self.tls_verifier) {
            return Err(Error::Origin);
        }
        let a = self.active.as_mut().ok_or(Error::Stale)?;
        if lease != a.lease || lease.epoch != self.epoch {
            return Err(Error::Stale);
        }
        if verified_host != HOST || !chain_valid || !time_valid {
            // Fail closed, never accept a second assertion for this session.
            self.active = None;
            self.route = None;
            return Err(Error::Tls);
        }
        a.tls = true;
        Ok(())
    }
    pub fn application(
        &mut self,
        actor: Origin,
        lease: Lease,
        host: &[u8],
        link: ObservedLink,
        now: u64,
    ) -> Result<(), Error> {
        if actor != Origin::Guardian(self.guardian) {
            return Err(Error::Origin);
        }
        if host != HOST {
            return Err(Error::Site);
        }
        let a = self.active.as_ref().ok_or(Error::Stale)?;
        if a.lease != lease || lease.epoch != self.epoch {
            return Err(Error::Stale);
        }
        if !a.tls {
            return Err(Error::Tls);
        }
        let result = self.route.as_mut().ok_or(Error::Blocked)?.check(
            &a.ticket,
            KEY,
            Class::OpaqueTls,
            link,
            now,
        );
        if result.is_err() {
            self.active = None;
            self.route = None;
        }
        Ok(result?)
    }
    pub fn lost(&mut self, actor: Origin, lease: Lease, now: u64) -> Result<(), Error> {
        if actor != Origin::Guardian(self.guardian) {
            return Err(Error::Origin);
        }
        let a = self.active.as_ref().ok_or(Error::Stale)?;
        if a.lease != lease {
            return Err(Error::Stale);
        }
        let result = self
            .route
            .as_mut()
            .ok_or(Error::Blocked)?
            .lost(&a.ticket, now);
        self.route = None;
        self.active = None;
        Ok(result?)
    }
}
