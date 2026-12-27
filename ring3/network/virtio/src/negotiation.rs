//! Explicit feature selection. Never touches hardware; no optional offloads.
pub const VERSION_1: u64 = 1 << 32;
pub const ACCESS_PLATFORM: u64 = 1 << 33;
pub const MAC: u64 = 1 << 5;
pub const REQUIRED: u64 = VERSION_1 | ACCESS_PLATFORM | MAC;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Phase,
    Required,
    DeviceRejected,
    NoGrant,
    Queue,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Phase {
    Reset,
    Offered,
    Accepted,
    Ready,
    Failed,
}
pub struct Negotiation {
    phase: Phase,
}
impl Default for Negotiation {
    fn default() -> Self {
        Self::new()
    }
}
impl Negotiation {
    pub const fn new() -> Self {
        Self {
            phase: Phase::Reset,
        }
    }
    pub fn phase(&self) -> Phase {
        self.phase
    }
    pub fn select(&mut self, offered: u64) -> Result<u64, Error> {
        if self.phase != Phase::Reset {
            return Err(Error::Phase);
        }
        if offered & REQUIRED != REQUIRED {
            self.phase = Phase::Failed;
            return Err(Error::Required);
        }
        self.phase = Phase::Offered;
        Ok(REQUIRED)
    }
    pub fn features_ok(&mut self, status: u8) -> Result<(), Error> {
        if self.phase != Phase::Offered {
            return Err(Error::Phase);
        }
        // ACKNOWLEDGE | DRIVER | FEATURES_OK and no FAILED/NEEDS_RESET.
        if status != 0x0b {
            self.phase = Phase::Failed;
            return Err(Error::DeviceRejected);
        }
        self.phase = Phase::Accepted;
        Ok(())
    }
    // Model only: actual guardian receipt must be checked by privileged owner.
    pub fn authorize(&mut self, exclusive_domain: bool, rx: u16, tx: u16) -> Result<(), Error> {
        if self.phase != Phase::Accepted {
            return Err(Error::Phase);
        }
        let error = if !exclusive_domain {
            Some(Error::NoGrant)
        } else if rx < 8 || tx < 8 {
            Some(Error::Queue)
        } else {
            None
        };
        if let Some(e) = error {
            self.phase = Phase::Failed;
            return Err(e);
        }
        self.phase = Phase::Ready;
        Ok(())
    }
}
