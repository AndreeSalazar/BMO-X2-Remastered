//! QEMU CPL3 profile policy fixture. No device or network.
#![no_std]
use bmo_redz::{Direction, Key, MAX_IMAGE, Policy, Rule, RustBridge, Transport, Zone, encode};
use bmo_redz_profiles::{Actor, Data, Decision, Entry, Purpose, Registry, Request};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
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
fn req(host: &str, purpose: Purpose, epoch: u64) -> Request<'_> {
    Request {
        profile: 1,
        host,
        purpose,
        data: Data::PublicRead,
        https: true,
        port: 443,
        transport: Transport::Tcp,
        epoch,
    }
}
fn run(mode: u64) -> Option<u64> {
    let entries = [
        entry("www.youtube.com", 43, Purpose::Page),
        entry("i.ytimg.com", 44, Purpose::Image),
    ];
    let owner = Actor::Owner(1);
    let browser = Actor::Browser(42);
    let mut r = Registry::new(1, &entries).ok()?;
    if r.preflight(browser, req("www.youtube.com", Purpose::Page, 1)) != Decision::NoPermission {
        return None;
    }
    if r.set(owner, 1, "www.youtube.com", true) != Decision::ApprovedLocal {
        return None;
    }
    let e = r.epoch();
    if r.preflight(browser, req("www.youtube.com", Purpose::Page, e)) != Decision::AwaitRelay
        || r.preflight(browser, req("i.ytimg.com", Purpose::Image, e)) != Decision::NoPermission
        || r.preflight(
            browser,
            req("cdn.example.googlevideo.com", Purpose::Media, e),
        ) != Decision::UnknownHost
    {
        return None;
    }
    if mode == 2 {
        if r.set(Actor::Network, 1, "i.ytimg.com", true) != Decision::OwnerOnly
            || r.preflight(browser, req("www.youtube.com.evil", Purpose::Page, e))
                != Decision::UnknownHost
            || r.preflight(
                browser,
                Request {
                    data: Data::Private,
                    ..req("www.youtube.com", Purpose::Page, e)
                },
            ) != Decision::PrivateData
        {
            return None;
        }
        if r.preflight(
            browser,
            req("https://www.youtube.com/?secret=x", Purpose::Page, e),
        ) != Decision::InvalidHost
            || r.events().last()?.host() != ""
        {
            return None;
        }
        return Some(0x272);
    }
    if mode != 1 {
        return None;
    }
    let p = r.requested_policy(owner).ok()?;
    let mut image = [0u8; MAX_IMAGE];
    let n = encode(&p, &mut image).ok()?;
    if RustBridge::load(&image[..n], &Policy::deny_all(), e, 0).is_ok() {
        return None;
    }
    let mut ceiling = Policy::deny_all();
    ceiling.insert(entries[0].rule).ok()?;
    let mut bridge = RustBridge::load(&image[..n], &ceiling, e, 0).ok()?;
    let old = bridge.open(entries[0].rule.key, 0).ok()?;
    if r.revoke_all(owner) != Decision::RevokedLocal {
        return None;
    }
    bridge.revoke(r.epoch()).ok()?;
    if bridge
        .dispatch(&old, entries[0].rule.key, b"test", 1, |_| ())
        .is_ok()
        || r.preflight(browser, req("www.youtube.com", Purpose::Page, e)) != Decision::Stale
    {
        return None;
    }
    Some(0x171)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    run(mode).unwrap_or(0xdead)
}
