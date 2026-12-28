//! CPL3 temporary-profile policy. Time observations are controlled fixtures.
#![no_std]
use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_navigation::{CloseReason, Error, Navigation, Visit};
use bmo_redz_profiles::{Actor, Data, Decision, Entry, Purpose, Request};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
const OWNER: Actor = Actor::Owner(1);
const BROWSER: Actor = Actor::Browser(42);
fn entry(host: &str, profile: u16, peer: u32, purpose: Purpose) -> Entry<'_> {
    Entry {
        profile,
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
            ms: 60000,
        },
    }
}
fn req(v: Visit, host: &str, purpose: Purpose) -> Request<'_> {
    Request {
        profile: v.profile(),
        host,
        purpose,
        data: Data::PublicRead,
        https: true,
        port: 443,
        transport: Transport::Tcp,
        epoch: v.epoch(),
    }
}
fn run(mode: u64) -> Option<u64> {
    let entries = [
        entry("www.youtube.com", 1, 43, Purpose::Page),
        entry("i.ytimg.com", 1, 44, Purpose::Image),
        entry("example.com", 2, 45, Purpose::Page),
    ];
    let mut ceiling = Policy::deny_all();
    for entry in entries {
        ceiling.insert(entry.rule).ok()?;
    }
    let mut n = Navigation::new(1, 42, &entries, &ceiling, 0).ok()?;
    let v = n.enter(OWNER, 1, 1, 10).ok()?;
    if n.requested_policy(OWNER, v, 1).ok()?.rules().count() != 2
        || n.preflight(BROWSER, v, req(v, "i.ytimg.com", Purpose::Image), 2)
            .ok()?
            != Decision::AwaitRelay
        || n.preflight(BROWSER, v, req(v, "example.com", Purpose::Page), 2)
            .ok()?
            != Decision::UnknownHost
    {
        return None;
    }
    if mode == 2 {
        if n.enter(BROWSER, 2, 2, 10) != Err(Error::Owner)
            || n.preflight(
                BROWSER,
                v,
                Request {
                    data: Data::Private,
                    ..req(v, "www.youtube.com", Purpose::Page)
                },
                2,
            )
            .ok()?
                != Decision::PrivateData
        {
            return None;
        }
        let next = n.enter(OWNER, 2, 3, 10).ok()?;
        if n.finish(BROWSER, v, 4) != Err(Error::Stale)
            || n.preflight(BROWSER, next, req(next, "example.com", Purpose::Page), 4)
                .ok()?
                != Decision::AwaitRelay
        {
            return None;
        }
        n.finish(BROWSER, next, 5).ok()?;
        if n.active().is_some() || n.last_close() != Some(CloseReason::TabClosed) {
            return None;
        }
        return Some(0x521);
    }
    if mode != 1 {
        return None;
    }
    n.tick(11).ok()?;
    if n.active().is_some()
        || n.last_close() != Some(CloseReason::Deadline)
        || n.registry().entries().any(|(_, a)| a)
    {
        return None;
    }
    let next = n.enter(OWNER, 1, 12, 10).ok()?;
    if next.serial() <= v.serial()
        || next.epoch() <= v.epoch()
        || n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 12)
            != Err(Error::Stale)
    {
        return None;
    }
    n.revoke_all(OWNER, 13).ok()?;
    if n.active().is_some() || n.registry().entries().any(|(_, a)| a) {
        return None;
    }
    Some(0x511)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    run(mode).unwrap_or(0xdead)
}
