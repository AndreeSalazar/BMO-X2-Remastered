//! The owner is the only grant source. Every subsequent policy intersects.
use bmo_redz::{Direction, Key, Policy, Rule};
pub const LAYERS: usize = 6;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum Role {
    Identity = 0,
    Application,
    Object,
    Destination,
    Protocol,
    Budget,
}
const ORDER: [Role; LAYERS] = [
    Role::Identity,
    Role::Application,
    Role::Object,
    Role::Destination,
    Role::Protocol,
    Role::Budget,
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum Class {
    Protocol = 0,
    Public,
    OpaqueTls,
    Private,
    File,
    Credential,
    Clipboard,
}
impl Class {
    pub const fn bit(self) -> u8 {
        1 << (self as u8)
    }
}
// Hard ceiling: raw private objects are never network-visible in this profile.
const SAFE: u8 = Class::Protocol.bit() | Class::Public.bit() | Class::OpaqueTls.bit();
const KNOWN: u8 = 0x7f;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Order,
    Mask,
    Denied,
    Redz(bmo_redz::Error),
}
impl From<bmo_redz::Error> for Error {
    fn from(e: bmo_redz::Error) -> Self {
        Self::Redz(e)
    }
}
#[derive(Clone)]
pub struct Envelope {
    pub policy: Policy,
    ingress: u8,
    egress: u8,
}
impl Envelope {
    // Trusted local authority input, not a network decoding API.
    pub fn new(policy: Policy, ingress: u8, egress: u8) -> Result<Self, Error> {
        if (ingress | egress) & !KNOWN != 0 {
            return Err(Error::Mask);
        }
        Ok(Self {
            policy,
            ingress,
            egress,
        })
    }
    fn mask(&self, d: Direction) -> u8 {
        match d {
            Direction::Ingress => self.ingress,
            Direction::Egress => self.egress,
        }
    }
}
#[derive(Clone)]
pub struct Layer {
    pub role: Role,
    pub ceiling: Envelope,
}
#[derive(Clone)]
pub struct Onion {
    effective: Policy,
    ingress: u8,
    egress: u8,
}
impl Onion {
    // A layer with a larger rule cannot grant it. A missing rule means deny,
    // not fallback. The order is canonical to catch duplicated/missing roles.
    pub fn compose(owner: &Envelope, layers: &[Layer; LAYERS]) -> Result<Self, Error> {
        if layers.iter().zip(ORDER).any(|(l, r)| l.role != r) {
            return Err(Error::Order);
        }
        let mut ingress = owner.ingress & SAFE;
        let mut egress = owner.egress & SAFE;
        for l in layers {
            ingress &= l.ceiling.ingress;
            egress &= l.ceiling.egress;
        }
        let mut policy = Policy::deny_all();
        'rule: for mut rule in owner.policy.rules() {
            for l in layers {
                let Some(limit) = l.ceiling.policy.lookup(rule.key) else {
                    continue 'rule;
                };
                rule.sessions = rule.sessions.min(limit.sessions);
                rule.bytes = rule.bytes.min(limit.bytes);
                rule.ms = rule.ms.min(limit.ms);
            }
            policy.insert(rule)?;
        }
        bmo_redz::admit(&policy, &owner.policy)?;
        Ok(Self {
            effective: policy,
            ingress,
            egress,
        })
    }
    pub fn rule(&self, key: Key) -> Option<Rule> {
        self.effective.lookup(key)
    }
    pub fn allowed(&self, key: Key, class: Class) -> bool {
        let mask = match key.direction {
            Direction::Ingress => self.ingress,
            Direction::Egress => self.egress,
        };
        self.rule(key).is_some() && mask & class.bit() != 0
    }
    pub(crate) fn admitted(&self) -> Result<bmo_redz::AdmittedPolicy, Error> {
        Ok(bmo_redz::admit(&self.effective, &self.effective)?)
    }
    // Bit0 = owner denies; bits1..6 = corresponding ceiling denies.
    // Audit is local, not returned to external peers.
    pub fn denial_mask(owner: &Envelope, layers: &[Layer; LAYERS], key: Key, class: Class) -> u8 {
        let mut m = 0;
        if owner.policy.lookup(key).is_none()
            || owner.mask(key.direction) & class.bit() == 0
            || SAFE & class.bit() == 0
        {
            m |= 1;
        }
        for (i, l) in layers.iter().enumerate() {
            if l.role != ORDER[i]
                || l.ceiling.policy.lookup(key).is_none()
                || l.ceiling.mask(key.direction) & class.bit() == 0
            {
                m |= 1 << (i + 1);
            }
        }
        m
    }
}
