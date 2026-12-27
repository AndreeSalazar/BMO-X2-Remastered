//! Offline REDZ admission in front of the HTTP origin-message adapter.
use crate::{Error, h1};
use bmo_redz::{Direction, Key, Policy, RustBridge, Session, Transport};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reject {
    Policy(bmo_redz::Error),
    Wire(Error),
    Route,
    Bundle,
}
impl From<bmo_redz::Error> for Reject {
    fn from(e: bmo_redz::Error) -> Self {
        Self::Policy(e)
    }
}

/// Registered locally, associated with the service identity by the caller.
/// No remote route is allowed to become a BMO capability.
#[derive(Clone, Copy)]
pub struct Route<'a> {
    pub service: u32,
    pub method: &'a [u8],
    pub host: &'a [u8],
    pub target: &'a [u8],
    pub max_body: usize,
}
pub struct HttpIngress<'a> {
    bridge: RustBridge,
    route: Route<'a>,
}
impl<'a> HttpIngress<'a> {
    pub fn load(
        image: &[u8],
        ceiling: &Policy,
        epoch: u64,
        time: u64,
        route: Route<'a>,
    ) -> Result<Self, Reject> {
        if route.service == 0
            || route.max_body > crate::MAX_BODY
            || route.method.is_empty()
            || !route.method.iter().copied().all(crate::token)
            || route.method == b"CONNECT"
            || !h1::valid_host(route.host)
            || !(h1::valid_target(route.target)
                || (route.method == b"OPTIONS" && route.target == b"*"))
        {
            return Err(Reject::Route);
        }
        Ok(Self {
            bridge: RustBridge::load(image, ceiling, epoch, time)?,
            route,
        })
    }
    pub fn open(&mut self, observed: Key, time: u64) -> Result<Session, Reject> {
        if observed.direction != Direction::Ingress
            || observed.transport != Transport::Tcp
            || observed.service != self.route.service
        {
            return Err(Reject::Route);
        }
        Ok(self.bridge.open(observed, time)?)
    }
    /// A complete, already bounded laboratory message. No streaming or TLS.
    /// A denied policy never reaches the parser; framing or route rejection
    /// never reaches the local handler. The caller authenticates context,
    /// associates route and ceiling, and owns the real transport.
    pub fn receive<T>(
        &mut self,
        session: &Session,
        observed: Key,
        bytes: &[u8],
        time: u64,
        handler: impl FnOnce(h1::Request<'_>) -> T,
    ) -> Result<T, Reject> {
        let route = self.route;
        let result = self
            .bridge
            .dispatch(session, observed, bytes, time, |raw| {
                let parsed = h1::request(raw).map_err(Reject::Wire)?;
                if parsed.consumed != raw.len() {
                    return Err(Reject::Bundle);
                }
                if parsed.method != route.method
                    || !parsed.host.eq_ignore_ascii_case(route.host)
                    || parsed.target != route.target
                {
                    return Err(Reject::Route);
                }
                let body_len = match parsed.body {
                    h1::Body::Empty => 0,
                    h1::Body::Fixed(b) => b.len(),
                    h1::Body::Chunked(c) => c.decoded_len(),
                    h1::Body::CloseDelimited(_) => return Err(Reject::Route),
                };
                if body_len > route.max_body {
                    return Err(Reject::Route);
                }
                Ok((handler(parsed), parsed.close))
            })?;
        match result {
            Ok((value, close)) => {
                if close {
                    self.bridge.close(session, observed, time)?;
                }
                Ok(value)
            }
            Err(err) => {
                self.bridge.close(session, observed, time)?;
                Err(err)
            }
        }
    }
    pub fn close(&mut self, session: &Session, observed: Key, time: u64) -> Result<(), Reject> {
        Ok(self.bridge.close(session, observed, time)?)
    }
    pub fn revoke(&mut self, epoch: u64) -> Result<(), Reject> {
        Ok(self.bridge.revoke(epoch)?)
    }
}
