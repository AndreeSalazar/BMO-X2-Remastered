//! Isolated CPL3 fixture: endpoint observations are synthetic, no actual IPC.
#![no_std]
use bmo_redz::{Direction, Key, MAX_IMAGE, Policy, Rule, RustBridge, Transport, Zone, encode};
use bmo_redz_control::{Endpoint, Error, Message, NO_SLOT, Observed, Op, Outcome, Reply, Service};
use bmo_redz_profiles::{Data, Decision, Entry, Purpose};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
const OWNER: Endpoint = Endpoint {
    channel: 11,
    generation: 1,
};
const BROWSER: Endpoint = Endpoint {
    channel: 12,
    generation: 1,
};
fn entry(host: &str, peer: u32, purpose: Purpose) -> Entry<'_> {
    Entry {
        profile: 1,
        host,
        purpose,
        rule: Rule {
            key: Key {
                direction: Direction::Egress,
                transport: Transport::Tcp,
                zone: Zone::Internet,
                port: 443,
                service: 8,
                principal: 42,
                peer,
            },
            sessions: 1,
            bytes: 65536,
            ms: 5000,
        },
    }
}
fn obs(endpoint: Endpoint) -> Observed {
    Observed {
        endpoint,
        data: Data::PublicRead,
    }
}
fn msg(op: Op, slot: u8, sequence: u16, epoch: u32) -> u64 {
    Message {
        op,
        slot,
        sequence,
        epoch,
    }
    .encode()
}
fn run(mode: u64) -> Option<u64> {
    let entries = [
        entry("www.youtube.com", 43, Purpose::Page),
        entry("i.ytimg.com", 44, Purpose::Image),
    ];
    let mut s = Service::new(1, 42, OWNER, BROWSER, &entries).ok()?;
    let grant = msg(Op::Allow, 0, 1, 1);
    if s.dispatch(obs(BROWSER), grant) != Err(Error::Role)
        || s.dispatch(
            obs(Endpoint {
                channel: 11,
                generation: 2,
            }),
            grant,
        ) != Err(Error::Endpoint)
    {
        return None;
    }
    let a = s.dispatch(obs(OWNER), grant).ok()?;
    if a.result != Outcome::Policy(Decision::ApprovedLocal)
        || Reply::decode(a.word()).ok()? != a
        || a.epoch != 2
    {
        return None;
    }
    if s.dispatch(obs(OWNER), grant) != Err(Error::Sequence) {
        return None;
    }
    let b = s.dispatch(obs(BROWSER), msg(Op::Probe, 0, 1, 2)).ok()?;
    if b.result != Outcome::Policy(Decision::AwaitRelay) || b.approved != 0 {
        return None;
    }
    if mode == 2 {
        if s.dispatch(obs(BROWSER), msg(Op::Probe, 1, 2, 2))
            .ok()?
            .result
            != Outcome::Policy(Decision::NoPermission)
            || s.dispatch(
                Observed {
                    endpoint: BROWSER,
                    data: Data::Private,
                },
                msg(Op::Probe, 0, 3, 2),
            )
            .ok()?
            .result
                != Outcome::Policy(Decision::PrivateData)
            || s.dispatch(obs(OWNER), msg(Op::Block, 0, 2, 1)) != Err(Error::Stale)
        {
            return None;
        }
        return Some(0x252);
    }
    if mode != 1 {
        return None;
    }
    let p = s.requested_policy(OWNER).ok()?;
    let mut image = [0; MAX_IMAGE];
    let n = encode(&p, &mut image).ok()?;
    if RustBridge::load(&image[..n], &Policy::deny_all(), 2, 0).is_ok() {
        return None;
    }
    let mut ceil = Policy::deny_all();
    ceil.insert(entries[0].rule).ok()?;
    let mut gate = RustBridge::load(&image[..n], &ceil, 2, 0).ok()?;
    let old = gate.open(entries[0].rule.key, 0).ok()?;
    let r = s
        .dispatch(obs(OWNER), msg(Op::Revoke, NO_SLOT, 2, 2))
        .ok()?;
    if r.result != Outcome::Policy(Decision::RevokedLocal) || r.epoch != 3 {
        return None;
    }
    gate.revoke(u64::from(r.epoch)).ok()?;
    if gate
        .dispatch(&old, entries[0].rule.key, b"no", 1, |_| ())
        .is_ok()
        || s.dispatch(obs(BROWSER), msg(Op::Probe, 0, 2, 2)) != Err(Error::Stale)
    {
        return None;
    }
    Some(0x151)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    run(mode).unwrap_or(0xdead)
}
