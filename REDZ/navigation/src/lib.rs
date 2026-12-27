//! Temporary owner-selected browsing profile, no transport or browser data.
#![no_std]
#![forbid(unsafe_code)]
use bmo_redz::{MAX_IMAGE, Policy, RustBridge, encode};
use bmo_redz_profiles::{Actor, Decision, Entry, Registry, Request};

pub const MAX_VISIT_MS: u64 = 60000;
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Owner,
    Profile,
    Time,
    Clock,
    Expired,
    Stale,
    Closed,
    Ceiling,
    Exhausted,
    Policy,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CloseReason {
    Owner,
    TabClosed,
    Deadline,
    Replacement,
    ClockFault,
    AdmissionFailed,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Visit {
    serial: u64,
    epoch: u64,
    profile: u16,
    deadline: u64,
}
impl Visit {
    pub fn serial(self) -> u64 {
        self.serial
    }
    pub fn epoch(self) -> u64 {
        self.epoch
    }
    pub fn profile(self) -> u16 {
        self.profile
    }
    pub fn deadline(self) -> u64 {
        self.deadline
    }
}
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct Metrics {
    pub entered: u64,
    pub closed: u64,
    pub expired: u64,
    pub replaced: u64,
    pub rejected: u64,
}
pub struct Navigation<'a> {
    registry: Registry<'a>,
    entries: &'a [Entry<'a>],
    ceiling: &'a Policy,
    owner: u64,
    browser: u32,
    active: Option<Visit>,
    bridge: Option<RustBridge>,
    serial: u64,
    clock: u64,
    last_close: Option<CloseReason>,
    metrics: Metrics,
}
impl<'a> Navigation<'a> {
    pub fn new(
        owner: u64,
        browser: u32,
        entries: &'a [Entry<'a>],
        ceiling: &'a Policy,
        now: u64,
    ) -> Result<Self, Error> {
        if browser == 0 || entries.iter().any(|e| e.rule.key.principal != browser) {
            return Err(Error::Profile);
        }
        Ok(Self {
            registry: Registry::new(owner, entries).map_err(|_| Error::Profile)?,
            entries,
            ceiling,
            owner,
            browser,
            active: None,
            bridge: None,
            serial: 0,
            clock: now,
            last_close: None,
            metrics: Metrics::default(),
        })
    }
    pub fn active(&self) -> Option<Visit> {
        self.active
    }
    pub fn last_close(&self) -> Option<CloseReason> {
        self.last_close
    }
    pub fn metrics(&self) -> Metrics {
        self.metrics
    }
    pub fn registry(&self) -> &Registry<'a> {
        &self.registry
    }
    fn close_internal(&mut self, reason: CloseReason) {
        let had = self.active.take().is_some();
        let _ = self.registry.revoke_all(Actor::Owner(self.owner));
        // Retire logical tickets before releasing the bridge. Physical
        // sockets and browser data are not owned by this laboratory.
        if let Some(mut bridge) = self.bridge.take() {
            let _ = bridge.revoke(self.registry.epoch());
        }
        self.last_close = Some(reason);
        if had {
            self.metrics.closed = self.metrics.closed.saturating_add(1);
            match reason {
                CloseReason::Deadline => {
                    self.metrics.expired = self.metrics.expired.saturating_add(1)
                }
                CloseReason::Replacement => {
                    self.metrics.replaced = self.metrics.replaced.saturating_add(1)
                }
                _ => {}
            }
        }
    }
    /// Called by the trusted local clock/timer, or before every operation.
    pub fn tick(&mut self, now: u64) -> Result<(), Error> {
        if now < self.clock {
            self.close_internal(CloseReason::ClockFault);
            return Err(Error::Clock);
        }
        self.clock = now;
        if self.active.is_some_and(|v| now >= v.deadline) {
            self.close_internal(CloseReason::Deadline);
        }
        Ok(())
    }
    /// One explicit owner action loads only the registered exact profile
    /// against the independent ceiling. No network callback is possible.
    pub fn enter(
        &mut self,
        actor: Actor,
        profile: u16,
        now: u64,
        ttl_ms: u64,
    ) -> Result<Visit, Error> {
        if actor != Actor::Owner(self.owner) {
            self.metrics.rejected = self.metrics.rejected.saturating_add(1);
            return Err(Error::Owner);
        }
        self.tick(now)?;
        if ttl_ms == 0 || ttl_ms > MAX_VISIT_MS {
            return Err(Error::Time);
        }
        let deadline = now.checked_add(ttl_ms).ok_or(Error::Time)?;
        if !self.entries.iter().any(|e| e.profile == profile) {
            return Err(Error::Profile);
        }
        let serial = self.serial.checked_add(1).ok_or(Error::Exhausted)?;
        if self.active.is_some() {
            self.close_internal(CloseReason::Replacement);
        }
        // Preflight all dependencies against the independent ceiling before
        // any visit becomes externally visible. Failure rolls back all.
        for entry in self.entries.iter().filter(|e| e.profile == profile) {
            let d = self.registry.set(actor, profile, entry.host, true);
            if !matches!(d, Decision::ApprovedLocal | Decision::AlreadySet) {
                self.close_internal(CloseReason::AdmissionFailed);
                return Err(Error::Policy);
            }
        }
        let result = (|| {
            let p = self
                .registry
                .requested_policy(actor)
                .map_err(|_| Error::Policy)?;
            let mut image = [0u8; MAX_IMAGE];
            let n = encode(&p, &mut image).map_err(|_| Error::Policy)?;
            RustBridge::load(&image[..n], self.ceiling, self.registry.epoch(), now)
                .map_err(|_| Error::Ceiling)
        })();
        let bridge = match result {
            Ok(b) => b,
            Err(e) => {
                self.close_internal(CloseReason::AdmissionFailed);
                return Err(e);
            }
        };
        let visit = Visit {
            serial,
            epoch: self.registry.epoch(),
            profile,
            deadline,
        };
        self.serial = serial;
        self.active = Some(visit);
        self.bridge = Some(bridge);
        self.metrics.entered = self.metrics.entered.saturating_add(1);
        Ok(visit)
    }
    fn current(&mut self, visit: Visit, now: u64) -> Result<(), Error> {
        self.tick(now)?;
        match self.active {
            Some(v) if v == visit => Ok(()),
            Some(_) => Err(Error::Stale),
            None if now >= visit.deadline => Err(Error::Expired),
            None => Err(Error::Closed),
        }
    }
    /// Browser observation is from the authenticated local adapter. A
    /// pending result STILL requires a distinct authenticated remote route.
    pub fn preflight(
        &mut self,
        actor: Actor,
        visit: Visit,
        request: Request<'_>,
        now: u64,
    ) -> Result<Decision, Error> {
        self.current(visit, now)?;
        if actor != Actor::Browser(self.browser) {
            return Err(Error::Owner);
        }
        if request.profile != visit.profile || request.epoch != visit.epoch {
            return Err(Error::Stale);
        }
        Ok(self.registry.preflight(actor, request))
    }
    pub fn finish(&mut self, actor: Actor, visit: Visit, now: u64) -> Result<(), Error> {
        if actor != Actor::Owner(self.owner) && actor != Actor::Browser(self.browser) {
            return Err(Error::Owner);
        }
        self.current(visit, now)?;
        self.close_internal(if actor == Actor::Owner(self.owner) {
            CloseReason::Owner
        } else {
            CloseReason::TabClosed
        });
        Ok(())
    }
    pub fn revoke_all(&mut self, actor: Actor, now: u64) -> Result<(), Error> {
        if actor != Actor::Owner(self.owner) {
            return Err(Error::Owner);
        }
        self.tick(now)?;
        if self.active.is_some() {
            self.close_internal(CloseReason::Owner);
        }
        Ok(())
    }
    pub fn requested_policy(
        &mut self,
        actor: Actor,
        visit: Visit,
        now: u64,
    ) -> Result<Policy, Error> {
        if actor != Actor::Owner(self.owner) {
            return Err(Error::Owner);
        }
        self.current(visit, now)?;
        self.registry
            .requested_policy(actor)
            .map_err(|_| Error::Policy)
    }
}
impl Drop for Navigation<'_> {
    fn drop(&mut self) {
        if self.active.is_some() {
            self.close_internal(CloseReason::Owner);
        }
    }
}
