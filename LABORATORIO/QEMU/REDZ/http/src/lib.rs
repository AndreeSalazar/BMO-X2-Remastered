//! REDZ owns HTTP admission, budgets and termination. Rust owns bytes.
//! Offline, fixed-length HTTP/1.1 profile, not a network listener.
#![no_std]
#![forbid(unsafe_code)]

use bmo_red_http::{Error as Wire, MAX_BODY, MAX_HEAD, h1, redz::Route};
use bmo_redz::{Direction, Error as Policy, Key, RustBridge, Session, Transport, Zone};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reject {
    Policy(Policy),
    Wire(Wire),
    Route,
    Closed,
    Budget,
    Trailing,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Metrics {
    pub bytes_copied: usize,
    /// Boundary probes, not total work of the HTTP codec.
    pub boundary_probes: usize,
    pub head_parses: usize,
    pub complete_parses: usize,
}

pub struct Flow<'a> {
    bridge: &'a mut RustBridge,
    session: Session,
    key: Key,
    route: Route<'a>,
    storage: &'a mut [u8],
    used: usize,
    head_end: Option<usize>,
    expected: Option<usize>,
    scanned: usize,
    last: u64,
    closed: bool,
    metrics: Metrics,
}

impl<'a> Flow<'a> {
    /// A single owned request in a closed laboratory. The trusted host
    /// supplies the key, route, clock and already admitted REDZ bridge.
    pub fn open(
        bridge: &'a mut RustBridge,
        key: Key,
        route: Route<'a>,
        storage: &'a mut [u8],
        now: u64,
    ) -> Result<Self, Reject> {
        if key.direction != Direction::Ingress
            || key.transport != Transport::Tcp
            || !matches!(key.zone, Zone::Lab | Zone::Loopback)
            || key.service != route.service
            || route.service == 0
            || route.max_body > MAX_BODY
            || route.method.is_empty()
            || route.host.is_empty()
            || route.target.is_empty()
            || storage.is_empty()
            || storage.len() > MAX_HEAD + MAX_BODY
        {
            return Err(Reject::Route);
        }
        let session = bridge.open(key, now).map_err(Reject::Policy)?;
        Ok(Self {
            bridge,
            session,
            key,
            route,
            storage,
            used: 0,
            head_end: None,
            expected: None,
            scanned: 0,
            last: now,
            closed: false,
            metrics: Metrics::default(),
        })
    }

    pub fn metrics(&self) -> Metrics {
        self.metrics
    }
    pub fn is_closed(&self) -> bool {
        self.closed
    }

    fn terminate(&mut self, now: u64) {
        if !self.closed {
            // If the supplied clock was rejected, retain the last valid tick.
            let _ = self
                .bridge
                .close(&self.session, self.key, now.max(self.last));
            self.storage[..self.used].fill(0);
            self.closed = true;
        }
    }

    /// Each nonempty fragment is charged BEFORE it is copied or inspected.
    /// An empty tick or untrusted clock cannot extend the session.
    /// One message only; never dispatch a pipelined suffix.
    pub fn feed<T>(
        &mut self,
        fragment: &[u8],
        now: u64,
        handler: impl FnOnce(h1::Request<'_>) -> T,
    ) -> Result<Option<T>, Reject> {
        if self.closed {
            return Err(Reject::Closed);
        }
        let charged = self
            .bridge
            .dispatch(&self.session, self.key, fragment, now, |_| ());
        if let Err(e) = charged {
            // The caller supplies the local monotonic clock. A quota failure
            // may already have advanced the gate; close at that tick.
            self.terminate(now);
            return Err(Reject::Policy(e));
        }
        self.last = now;
        let outcome = self.accept(fragment, handler);
        if !matches!(outcome, Ok(None)) {
            self.terminate(now);
        }
        outcome
    }

    fn accept<T>(
        &mut self,
        fragment: &[u8],
        handler: impl FnOnce(h1::Request<'_>) -> T,
    ) -> Result<Option<T>, Reject> {
        let end = self
            .used
            .checked_add(fragment.len())
            .ok_or(Reject::Budget)?;
        let dst = self.storage.get_mut(self.used..end).ok_or(Reject::Budget)?;
        dst.copy_from_slice(fragment);
        self.used = end;
        self.metrics.bytes_copied += fragment.len();
        if self.head_end.is_none() {
            // Inspect each candidate boundary at most once, even in 1-byte fragments.
            while self.scanned + 4 <= self.used && self.scanned + 4 <= MAX_HEAD {
                self.metrics.boundary_probes += 1;
                let at = self.scanned;
                self.scanned += 1;
                if self.storage[at..at + 4] == *b"\r\n\r\n" {
                    self.head_end = Some(at + 4);
                    break;
                }
            }
            let Some(head) = self.head_end else {
                return if self.used >= MAX_HEAD {
                    Err(Reject::Budget)
                } else {
                    Ok(None)
                };
            };
            self.metrics.head_parses += 1;
            let prefix = &self.storage[..head];
            // The common codec validates syntax/framing first.
            let probe = h1::request(prefix);
            match probe {
                Ok(ref r) => {
                    if r.consumed != head {
                        return Err(Reject::Trailing);
                    }
                    Self::route_check(&self.route, r)?;
                }
                Err(Wire::NeedMore) => {}
                Err(e) => return Err(Reject::Wire(e)),
            }
            // This profile deliberately does not stream chunked yet.
            // The codec, not this scan, owns protocol validation.
            let mut length = 0usize;
            for row in prefix.split(|&b| b == b'\n').skip(1) {
                let Some(colon) = row.iter().position(|&b| b == b':') else {
                    continue;
                };
                let (name, val) = row.split_at(colon);
                if name.eq_ignore_ascii_case(b"transfer-encoding") {
                    return Err(Reject::Wire(Wire::Unsupported));
                }
                if name.eq_ignore_ascii_case(b"content-length") {
                    let value =
                        core::str::from_utf8(&val[1..]).map_err(|_| Reject::Wire(Wire::Syntax))?;
                    length = value
                        .trim_matches([' ', '\t', '\r'])
                        .parse()
                        .map_err(|_| Reject::Wire(Wire::Limit))?;
                }
            }
            if length > self.route.max_body {
                return Err(Reject::Budget);
            }
            let expected = head.checked_add(length).ok_or(Reject::Budget)?;
            if expected > self.storage.len() {
                return Err(Reject::Budget);
            }
            self.expected = Some(expected);
        }
        let expected = self.expected.ok_or(Reject::Budget)?;
        if self.used < expected {
            return Ok(None);
        }
        if self.used != expected {
            return Err(Reject::Trailing);
        }
        self.metrics.complete_parses += 1;
        let request = h1::request(&self.storage[..self.used]).map_err(Reject::Wire)?;
        if request.consumed != self.used {
            return Err(Reject::Trailing);
        }
        Self::route_check(&self.route, &request)?;
        Ok(Some(handler(request)))
    }

    fn route_check(route: &Route<'_>, request: &h1::Request<'_>) -> Result<(), Reject> {
        if request.method != route.method
            || !request.host.eq_ignore_ascii_case(route.host)
            || request.target != route.target
        {
            return Err(Reject::Route);
        }
        match request.body {
            h1::Body::Empty => Ok(()),
            h1::Body::Fixed(body) if body.len() <= route.max_body => Ok(()),
            _ => Err(Reject::Route),
        }
    }

    /// EOF before a completed message is a terminal truncation.
    pub fn eof(&mut self) -> Result<(), Reject> {
        if self.closed {
            return Err(Reject::Closed);
        }
        self.terminate(self.last);
        Err(Reject::Wire(Wire::Truncated))
    }
}
impl Drop for Flow<'_> {
    fn drop(&mut self) {
        self.terminate(self.last);
    }
}
