//! Local site-profile policy and bounded diagnostics, no transport authority.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{Direction, Policy, Rule, Transport, Zone};
pub const MAX_ENTRIES: usize = 16;
pub const MAX_AUDIT: usize = 16;
pub const MAX_HOST: usize = 253;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Purpose {
    Page,
    Image,
    Media,
    Api,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Data {
    PublicRead,
    Credential,
    Private,
    Upload,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Actor {
    Owner(u64),
    Browser(u32),
    Network,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Decision {
    AwaitRelay,
    UnknownHost,
    InvalidHost,
    NoPermission,
    WrongContext,
    WrongPurpose,
    PrivateData,
    WrongTransport,
    Stale,
    OwnerOnly,
    ApprovedLocal,
    RevokedLocal,
    AlreadySet,
    Exhausted,
}

#[derive(Clone, Copy, Debug)]
pub struct Entry<'a> {
    pub profile: u16,
    pub host: &'a str,
    pub purpose: Purpose,
    pub rule: Rule,
}
#[derive(Clone, Copy, Debug)]
pub struct Request<'a> {
    pub profile: u16,
    pub host: &'a str,
    pub purpose: Purpose,
    pub data: Data,
    pub https: bool,
    pub port: u16,
    pub transport: Transport,
    pub epoch: u64,
}
#[derive(Clone, Copy)]
pub struct Event {
    pub sequence: u64,
    pub epoch: u64,
    pub profile: u16,
    pub reason: Decision,
    host: [u8; MAX_HOST],
    length: u8,
}
impl Event {
    const EMPTY: Self = Self {
        sequence: 0,
        epoch: 0,
        profile: 0,
        reason: Decision::WrongContext,
        host: [0; MAX_HOST],
        length: 0,
    };
    pub fn host(&self) -> &str {
        core::str::from_utf8(&self.host[..usize::from(self.length)]).unwrap_or("")
    }
}
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct Counters {
    pub pending: u64,
    pub denied: u64,
    pub changes: u64,
    pub overwritten: u64,
}
pub fn canonical_host(h: &str) -> bool {
    if h.len() > MAX_HOST || !h.contains('.') {
        return false;
    }
    // Only canonical ASCII DNS host labels, no URL, wildcard, port, IP or trailing dot.
    let mut last = "";
    for label in h.split('.') {
        if label.is_empty()
            || label.len() > 63
            || label.starts_with('-')
            || label.ends_with('-')
            || label.starts_with("xn--")
            || !label
                .bytes()
                .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        {
            return false;
        }
        last = label;
    }
    // Avoid ambiguous all-numeric final label and raw IPv4 address.
    last.bytes().any(|b| b.is_ascii_lowercase())
}
pub struct Registry<'a> {
    owner: u64,
    entries: &'a [Entry<'a>],
    approved: u16,
    epoch: u64,
    events: [Event; MAX_AUDIT],
    cursor: usize,
    used: usize,
    sequence: u64,
    counters: Counters,
}
impl<'a> Registry<'a> {
    pub fn new(owner: u64, entries: &'a [Entry<'a>]) -> Result<Self, Decision> {
        if owner == 0 || entries.is_empty() || entries.len() > MAX_ENTRIES {
            return Err(Decision::WrongContext);
        }
        for (i, e) in entries.iter().enumerate() {
            if e.profile == 0
                || !canonical_host(e.host)
                || e.rule.validate().is_err()
                || e.rule.key.direction != Direction::Egress
                || e.rule.key.zone != Zone::Internet
                || e.rule.key.transport != Transport::Tcp
                || e.rule.key.port != 443
                || entries[..i].iter().any(|prev| {
                    prev.rule.key == e.rule.key
                        || (prev.profile == e.profile && prev.host == e.host)
                })
            {
                return Err(Decision::WrongContext);
            }
        }
        Ok(Self {
            owner,
            entries,
            approved: 0,
            epoch: 1,
            events: [Event::EMPTY; MAX_AUDIT],
            cursor: 0,
            used: 0,
            sequence: 0,
            counters: Counters::default(),
        })
    }
    pub fn epoch(&self) -> u64 {
        self.epoch
    }
    pub fn counters(&self) -> Counters {
        self.counters
    }
    pub fn entries(&self) -> impl Iterator<Item = (&Entry<'a>, bool)> {
        self.entries
            .iter()
            .enumerate()
            .map(|(i, e)| (e, self.approved & (1 << i) != 0))
    }
    pub fn events(&self) -> impl Iterator<Item = &Event> {
        (0..self.used).map(|i| &self.events[(self.cursor + MAX_AUDIT - self.used + i) % MAX_AUDIT])
    }
    fn log(&mut self, profile: u16, host: &str, reason: Decision) {
        match reason {
            Decision::AwaitRelay => self.counters.pending = self.counters.pending.saturating_add(1),
            Decision::ApprovedLocal | Decision::RevokedLocal => {
                self.counters.changes = self.counters.changes.saturating_add(1)
            }
            Decision::AlreadySet => {}
            _ => self.counters.denied = self.counters.denied.saturating_add(1),
        }
        self.sequence = self.sequence.saturating_add(1);
        let mut event = Event {
            sequence: self.sequence,
            epoch: self.epoch,
            profile,
            reason,
            ..Event::EMPTY
        };
        // Invalid inputs may contain URLs, secrets or controls. Never record them.
        if canonical_host(host) {
            event.host[..host.len()].copy_from_slice(host.as_bytes());
            event.length = host.len() as u8;
        }
        self.events[self.cursor] = event;
        self.cursor = (self.cursor + 1) % MAX_AUDIT;
        if self.used == MAX_AUDIT {
            self.counters.overwritten = self.counters.overwritten.saturating_add(1);
        } else {
            self.used += 1;
        }
    }
    fn find(&self, profile: u16, host: &str) -> Option<usize> {
        self.entries
            .iter()
            .position(|e| e.profile == profile && e.host == host)
    }
    /// Approval is local: it cannot connect to a site or accept data.
    pub fn set(&mut self, actor: Actor, profile: u16, host: &str, allow: bool) -> Decision {
        let result = if actor != Actor::Owner(self.owner) {
            Decision::OwnerOnly
        } else if !canonical_host(host) {
            Decision::InvalidHost
        } else if let Some(i) = self.find(profile, host) {
            let mask = 1u16 << i;
            if (self.approved & mask != 0) == allow {
                Decision::AlreadySet
            } else if let Some(next) = self.epoch.checked_add(1) {
                self.epoch = next;
                if allow {
                    self.approved |= mask;
                    Decision::ApprovedLocal
                } else {
                    self.approved &= !mask;
                    Decision::RevokedLocal
                }
            } else {
                Decision::Exhausted
            }
        } else {
            Decision::UnknownHost
        };
        // Do not record untrusted actor-supplied data, even valid domains.
        self.log(
            profile,
            if actor == Actor::Owner(self.owner) {
                host
            } else {
                ""
            },
            result,
        );
        result
    }
    pub fn revoke_all(&mut self, actor: Actor) -> Decision {
        let result = if actor != Actor::Owner(self.owner) {
            Decision::OwnerOnly
        } else if self.approved == 0 {
            Decision::AlreadySet
        } else if let Some(next) = self.epoch.checked_add(1) {
            self.approved = 0;
            self.epoch = next;
            Decision::RevokedLocal
        } else {
            self.approved = 0;
            Decision::Exhausted
        };
        self.log(0, "", result);
        result
    }
    /// The authenticated local browser adapter supplies Actor and observed
    /// metadata. TLS/DNS/relay still require their independent verifier.
    pub fn preflight(&mut self, actor: Actor, r: Request<'_>) -> Decision {
        let trusted = matches!(actor,Actor::Browser(p) if p!=0 && self.entries.iter().any(|e|e.rule.key.principal==p && e.profile==r.profile));
        let result = if !trusted {
            Decision::WrongContext
        } else if r.epoch != self.epoch {
            Decision::Stale
        } else if !r.https || r.port != 443 || r.transport != Transport::Tcp {
            Decision::WrongTransport
        } else if r.data != Data::PublicRead {
            Decision::PrivateData
        } else if !canonical_host(r.host) {
            Decision::InvalidHost
        } else if let Some(i) = self.find(r.profile, r.host) {
            let e = &self.entries[i];
            if actor != Actor::Browser(e.rule.key.principal) {
                Decision::WrongContext
            } else if e.purpose != r.purpose {
                Decision::WrongPurpose
            } else if self.approved & (1 << i) == 0 {
                Decision::NoPermission
            } else {
                Decision::AwaitRelay
            }
        } else {
            Decision::UnknownHost
        };
        self.log(r.profile, if trusted { r.host } else { "" }, result);
        result
    }
    /// A requested policy image is NOT an admitted route. The independent
    /// ceiling, RustBridge and RouteGuard must still admit it at this epoch.
    pub fn requested_policy(&self, actor: Actor) -> Result<Policy, Decision> {
        if actor != Actor::Owner(self.owner) {
            return Err(Decision::OwnerOnly);
        }
        let mut p = Policy::deny_all();
        for (e, approved) in self.entries() {
            if approved {
                p.insert(e.rule).map_err(|_| Decision::WrongContext)?;
            }
        }
        Ok(p)
    }
}
