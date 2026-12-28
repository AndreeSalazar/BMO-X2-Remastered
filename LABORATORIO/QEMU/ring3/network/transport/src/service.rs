//! A single local static route, stream fragments charged before parser.
use bmo_red_http::{Error as HttpError, h1};
use bmo_redz::{self as rz, Key, Policy, RustBridge, Session};

const REQUEST_MAX: usize = 4096;
const FRAGMENT_MAX: usize = 64;
pub const PAGE: &[u8] = b" BMO-X2_R / RED MAESTRO\nRust + REDZ: autorizado\n";
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Policy(rz::Error),
    Wire(HttpError),
    Route,
    Limit,
    Closed,
}
impl From<rz::Error> for Error {
    fn from(e: rz::Error) -> Self {
        Self::Policy(e)
    }
}
pub struct LocalServer {
    gate: RustBridge,
    ingress: Key,
    egress: Key,
    rx: Option<Session>,
    tx: Option<Session>,
    buffer: [u8; REQUEST_MAX],
    len: usize,
    fragments: usize,
    done: bool,
}
impl LocalServer {
    /// All keys are independently assigned by the local registry. This
    /// fixture never authenticates an IP address as a real principal.
    pub fn load(
        img: &[u8],
        ceiling: &Policy,
        ingress: Key,
        egress: Key,
        epoch: u64,
        now: u64,
    ) -> Result<Self, Error> {
        if ingress.zone != rz::Zone::Lab
            || ingress.port != 8080
            || ingress.direction != rz::Direction::Ingress
            || egress.direction != rz::Direction::Egress
            || ingress.transport != rz::Transport::Tcp
            || egress
                != (Key {
                    direction: rz::Direction::Egress,
                    ..ingress
                })
        {
            return Err(Error::Route);
        }
        Ok(Self {
            gate: RustBridge::load(img, ceiling, epoch, now)?,
            ingress,
            egress,
            rx: None,
            tx: None,
            buffer: [0; REQUEST_MAX],
            len: 0,
            fragments: 0,
            done: false,
        })
    }
    pub fn open(&mut self, now: u64) -> Result<(), Error> {
        if self.rx.is_some() || self.done {
            return Err(Error::Closed);
        }
        let rx = self.gate.open(self.ingress, now)?;
        match self.gate.open(self.egress, now) {
            Ok(tx) => {
                self.rx = Some(rx);
                self.tx = Some(tx);
                Ok(())
            }
            Err(e) => {
                self.gate.close(&rx, self.ingress, now)?;
                Err(e.into())
            }
        }
    }
    fn finish(&mut self, now: u64) {
        if let Some(rx) = self.rx.take() {
            let _ = self.gate.close(&rx, self.ingress, now);
        }
        if let Some(tx) = self.tx.take() {
            let _ = self.gate.close(&tx, self.egress, now);
        }
        self.buffer.fill(0);
        self.len = 0;
        self.done = true;
    }
    /// Charge each fresh stream fragment exactly once. Scan only newly
    /// appended bytes plus the last three old bytes for header delimiter.
    /// This lab route accepts GET /, empty body, one request, no pipelining.
    /// A response is charged to the separate egress session before publication.
    pub fn feed(
        &mut self,
        observed: Key,
        chunk: &[u8],
        now: u64,
        out: &mut [u8],
    ) -> Result<Option<usize>, Error> {
        if self.done {
            return Err(Error::Closed);
        }
        let rx = self.rx.as_ref().ok_or(Error::Closed)?;
        let result = self.gate.dispatch(rx, observed, chunk, now, |raw| {
            let old = self.len;
            let end = old.checked_add(raw.len()).ok_or(Error::Limit)?;
            if end > self.buffer.len() || self.fragments >= FRAGMENT_MAX {
                return Err(Error::Limit);
            }
            self.fragments += 1;
            self.buffer[old..end].copy_from_slice(raw);
            self.len = end;
            if !self.buffer[old.saturating_sub(3)..end]
                .windows(4)
                .any(|s| s == b"\r\n\r\n")
            {
                return Ok(false);
            }
            let p = h1::request(&self.buffer[..end]).map_err(Error::Wire)?;
            if p.consumed != end
                || p.method != b"GET"
                || p.target != b"/"
                || !p.host.eq_ignore_ascii_case(b"bmo.test:8080")
                || !matches!(p.body, h1::Body::Empty | h1::Body::Fixed([]))
            {
                return Err(Error::Route);
            }
            Ok(true)
        });
        // A foreign identity does not close another client's valid session.
        let ready = match result {
            Err(e) => {
                if observed == self.ingress {
                    self.finish(now);
                }
                return Err(e.into());
            }
            Ok(Err(e)) => {
                self.finish(now);
                return Err(e);
            }
            Ok(Ok(v)) => v,
        };
        if !ready {
            return Ok(None);
        }
        // Serialize into a private scratch buffer first, never publish bytes
        // before the separate egress policy has accepted the exact byte count.
        let mut scratch = [0u8; 512];
        let n = match h1::write::response(&mut scratch, 200, PAGE) {
            Ok(n) => n,
            Err(e) => {
                self.finish(now);
                return Err(Error::Wire(e));
            }
        };
        if n > out.len() {
            self.finish(now);
            return Err(Error::Limit);
        }
        let tx = self.tx.as_ref().ok_or(Error::Closed)?;
        let published = self
            .gate
            .dispatch(tx, self.egress, &scratch[..n], now, |payload| {
                out[..n].copy_from_slice(payload)
            });
        self.finish(now);
        published.map_err(Error::Policy)?;
        Ok(Some(n))
    }
    pub fn revoke(&mut self, epoch: u64) -> Result<(), Error> {
        self.gate.revoke(epoch)?;
        self.rx = None;
        self.tx = None;
        self.buffer.fill(0);
        self.done = true;
        Ok(())
    }
}
