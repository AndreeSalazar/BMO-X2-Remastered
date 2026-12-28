use bmo_redz::{Direction, Key, MAX_IMAGE, Policy, Rule, RustBridge, Transport, Zone, encode};
use bmo_redz_profiles::*;
const OWNER: Actor = Actor::Owner(1);
const BRAVE: Actor = Actor::Browser(42);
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
            ms: 5000,
        },
    }
}
fn request(host: &str, purpose: Purpose, epoch: u64) -> Request<'_> {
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
fn entries() -> [Entry<'static>; 3] {
    [
        entry("www.youtube.com", 1, 43, Purpose::Page),
        entry("i.ytimg.com", 1, 44, Purpose::Image),
        entry("www.youtube-nocookie.com", 2, 45, Purpose::Page),
    ]
}
#[test]
fn deny_default_and_separate_dependencies() {
    let entries = entries();
    let mut r = Registry::new(1, &entries).unwrap();
    assert_eq!(
        r.preflight(BRAVE, request("www.youtube.com", Purpose::Page, 1)),
        Decision::NoPermission
    );
    assert_eq!(
        r.set(OWNER, 1, "www.youtube.com", true),
        Decision::ApprovedLocal
    );
    let e = r.epoch();
    assert_eq!(
        r.preflight(BRAVE, request("www.youtube.com", Purpose::Page, e)),
        Decision::AwaitRelay
    );
    assert_eq!(
        r.preflight(BRAVE, request("i.ytimg.com", Purpose::Image, e)),
        Decision::NoPermission
    );
    assert_eq!(
        r.preflight(
            BRAVE,
            request("rr1.example.googlevideo.com", Purpose::Media, e)
        ),
        Decision::UnknownHost
    );
    assert_eq!(
        r.set(OWNER, 1, "rr1.example.googlevideo.com", true),
        Decision::UnknownHost
    );
    assert_eq!(r.requested_policy(OWNER).unwrap().rules().count(), 1);
    assert_eq!(r.entries().filter(|(_, a)| *a).count(), 1);
}
#[test]
fn origin_purpose_transport_and_data() {
    let entries = entries();
    let mut r = Registry::new(1, &entries).unwrap();
    r.set(OWNER, 1, "www.youtube.com", true);
    let e = r.epoch();
    let base = request("www.youtube.com", Purpose::Page, e);
    assert_eq!(r.preflight(Actor::Network, base), Decision::WrongContext);
    assert_eq!(r.preflight(Actor::Browser(9), base), Decision::WrongContext);
    assert_eq!(
        r.preflight(BRAVE, Request { profile: 2, ..base }),
        Decision::UnknownHost
    );
    assert_eq!(
        r.preflight(
            BRAVE,
            Request {
                purpose: Purpose::Media,
                ..base
            }
        ),
        Decision::WrongPurpose
    );
    for data in [Data::Credential, Data::Private, Data::Upload] {
        assert_eq!(
            r.preflight(BRAVE, Request { data, ..base }),
            Decision::PrivateData
        );
    }
    for change in [
        Request {
            https: false,
            ..base
        },
        Request { port: 80, ..base },
        Request {
            transport: Transport::Udp,
            ..base
        },
    ] {
        assert_eq!(r.preflight(BRAVE, change), Decision::WrongTransport);
    }
    assert_eq!(
        r.set(Actor::Network, 1, "i.ytimg.com", true),
        Decision::OwnerOnly
    );
    assert!(r.requested_policy(BRAVE).is_err());
}
#[test]
fn exact_hostname_and_sanitized_audit() {
    let entries = entries();
    let mut r = Registry::new(1, &entries).unwrap();
    for re in ["www.youtube.com.evil", "youtube.com", "youtu.be"] {
        assert_eq!(
            r.preflight(BRAVE, request(re, Purpose::Page, 1)),
            Decision::UnknownHost
        );
        assert_eq!(r.events().last().unwrap().host(), re);
    }
    for re in [
        "*.youtube.com",
        "https://www.youtube.com/secret?password=123",
        "user@www.youtube.com",
        "www.youtube.com:443",
        "127.0.0.1",
        "www.youtube.com.",
        "WWW.youtube.com",
        "xn--test.com",
        "www.youtube.com\nsecret",
    ] {
        assert_eq!(
            r.preflight(BRAVE, request(re, Purpose::Page, 1)),
            Decision::InvalidHost
        );
        assert_eq!(r.events().last().unwrap().host(), "");
    }
    r.preflight(
        Actor::Network,
        request("secret.example.com", Purpose::Page, 1),
    );
    assert_eq!(r.events().last().unwrap().host(), "");
}
#[test]
fn epoch_revocation_and_independent_ceiling() {
    let entries = entries();
    let mut r = Registry::new(1, &entries).unwrap();
    assert_eq!(
        r.set(OWNER, 1, "www.youtube.com", true),
        Decision::ApprovedLocal
    );
    let e = r.epoch();
    assert_eq!(
        r.set(OWNER, 1, "www.youtube.com", true),
        Decision::AlreadySet
    );
    assert_eq!(r.epoch(), e);
    assert_eq!(
        r.set(OWNER, 1, "i.ytimg.com", true),
        Decision::ApprovedLocal
    );
    assert_eq!(
        r.preflight(BRAVE, request("www.youtube.com", Purpose::Page, e)),
        Decision::Stale
    );
    let p = r.requested_policy(OWNER).unwrap();
    let mut image = [0; MAX_IMAGE];
    let len = encode(&p, &mut image).unwrap();
    assert!(RustBridge::load(&image[..len], &Policy::deny_all(), r.epoch(), 0).is_err());
    let mut ceiling = Policy::deny_all();
    ceiling.insert(entries[0].rule).unwrap();
    assert!(RustBridge::load(&image[..len], &ceiling, r.epoch(), 0).is_err());
    ceiling.insert(entries[1].rule).unwrap();
    let mut gate = RustBridge::load(&image[..len], &ceiling, r.epoch(), 0).unwrap();
    let old = gate.open(entries[0].rule.key, 0).unwrap();
    assert_eq!(r.revoke_all(OWNER), Decision::RevokedLocal);
    gate.revoke(r.epoch()).unwrap();
    assert!(
        gate.dispatch(&old, entries[0].rule.key, b"test", 1, |_| panic!("revoked"))
            .is_err()
    );
    assert_eq!(r.requested_policy(OWNER).unwrap().rules().count(), 0);
}
#[test]
fn audit_is_bounded_and_visible() {
    let entries = entries();
    let mut r = Registry::new(1, &entries).unwrap();
    for _ in 0..50 {
        r.preflight(BRAVE, request("cdn.example.com", Purpose::Media, 1));
    }
    assert_eq!(r.events().count(), MAX_AUDIT);
    assert_eq!(r.counters().denied, 50);
    assert_eq!(r.counters().overwritten, 34);
    assert_eq!(r.events().next().unwrap().sequence, 35);
    assert_eq!(r.events().last().unwrap().sequence, 50);
}
#[test]
fn rejects_config_duplicates_and_unsafe_hosts() {
    let mut entries = entries();
    entries[1].host = entries[0].host;
    assert!(Registry::new(1, &entries).is_err());
    entries[1].host = "*.ytimg.com";
    assert!(Registry::new(1, &entries).is_err());
    entries[1].host = "i.ytimg.com";
    entries[1].rule.key = entries[0].rule.key;
    assert!(Registry::new(1, &entries).is_err());
}
