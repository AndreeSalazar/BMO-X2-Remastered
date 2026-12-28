use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_navigation::*;
use bmo_redz_profiles::{Actor, Data, Decision, Entry, Purpose, Request};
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
fn entries() -> [Entry<'static>; 3] {
    [
        entry("www.youtube.com", 1, 43, Purpose::Page),
        entry("i.ytimg.com", 1, 44, Purpose::Image),
        entry("example.com", 2, 45, Purpose::Page),
    ]
}
fn ceiling(entries: &[Entry<'_>]) -> Policy {
    let mut p = Policy::deny_all();
    for e in entries {
        p.insert(e.rule).unwrap();
    }
    p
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
#[test]
fn enter_approved_exact_profile_automatically() {
    let e = entries();
    let ceil = ceiling(&e);
    let mut n = Navigation::new(1, 42, &e, &ceil, 0).unwrap();
    assert_eq!(n.active(), None);
    let v = n.enter(OWNER, 1, 10, 1000).unwrap();
    assert_eq!(v.deadline(), 1010);
    assert_eq!(n.requested_policy(OWNER, v, 11).unwrap().rules().count(), 2);
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 11),
        Ok(Decision::AwaitRelay)
    );
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "i.ytimg.com", Purpose::Image), 11),
        Ok(Decision::AwaitRelay)
    );
    assert_eq!(
        n.preflight(
            BROWSER,
            v,
            req(v, "www.youtube.com.evil", Purpose::Page),
            11
        ),
        Ok(Decision::UnknownHost)
    );
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "example.com", Purpose::Page), 11),
        Ok(Decision::UnknownHost)
    );
    assert_eq!(
        n.preflight(
            BROWSER,
            v,
            Request {
                data: Data::Private,
                ..req(v, "www.youtube.com", Purpose::Page)
            },
            11
        ),
        Ok(Decision::PrivateData)
    );
}
#[test]
fn expiration_even_without_traffic_and_no_extension() {
    let e = entries();
    let ceil = ceiling(&e);
    let mut n = Navigation::new(1, 42, &e, &ceil, 0).unwrap();
    let v = n.enter(OWNER, 1, 0, 30).unwrap();
    assert!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 29)
            .is_ok()
    );
    n.tick(30).unwrap();
    assert_eq!(n.active(), None);
    assert_eq!(n.last_close(), Some(CloseReason::Deadline));
    assert_eq!(n.registry().entries().filter(|(_, a)| *a).count(), 0);
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 30),
        Err(Error::Expired)
    );
    assert_eq!(n.metrics().expired, 1);
    n.tick(40).unwrap();
    assert_eq!(n.metrics().expired, 1);
}
#[test]
fn closing_and_reentering_rejects_old_tab() {
    let e = entries();
    let ceil = ceiling(&e);
    let mut n = Navigation::new(1, 42, &e, &ceil, 0).unwrap();
    let v = n.enter(OWNER, 1, 0, 100).unwrap();
    n.finish(BROWSER, v, 1).unwrap();
    assert_eq!(n.last_close(), Some(CloseReason::TabClosed));
    assert!(matches!(
        n.requested_policy(OWNER, v, 1),
        Err(Error::Closed)
    ));
    let again = n.enter(OWNER, 1, 2, 100).unwrap();
    assert!(again.serial() > v.serial() && again.epoch() > v.epoch());
    assert_eq!(n.finish(BROWSER, v, 3), Err(Error::Stale));
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 3),
        Err(Error::Stale)
    );
    assert_eq!(n.active(), Some(again));
}
#[test]
fn switching_retires_old_scope_and_owner_required() {
    let e = entries();
    let ceil = ceiling(&e);
    let mut n = Navigation::new(1, 42, &e, &ceil, 0).unwrap();
    assert_eq!(n.enter(BROWSER, 1, 0, 100), Err(Error::Owner));
    assert_eq!(n.enter(Actor::Network, 1, 0, 100), Err(Error::Owner));
    let v = n.enter(OWNER, 1, 0, 100).unwrap();
    let next = n.enter(OWNER, 2, 1, 100).unwrap();
    assert_eq!(n.metrics().replaced, 1);
    assert_eq!(n.last_close(), Some(CloseReason::Replacement));
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 1),
        Err(Error::Stale)
    );
    assert_eq!(
        n.preflight(BROWSER, next, req(next, "example.com", Purpose::Page), 1),
        Ok(Decision::AwaitRelay)
    );
    assert_eq!(
        n.preflight(
            Actor::Browser(7),
            next,
            req(next, "example.com", Purpose::Page),
            1
        ),
        Err(Error::Owner)
    );
    assert_eq!(
        n.requested_policy(OWNER, next, 1).unwrap().rules().count(),
        1
    );
    n.revoke_all(OWNER, 2).unwrap();
    assert_eq!(n.active(), None);
}
#[test]
fn independent_ceiling_failure_rolls_back_every_entry() {
    let e = entries();
    let mut ceil = Policy::deny_all();
    ceil.insert(e[0].rule).unwrap();
    let mut n = Navigation::new(1, 42, &e, &ceil, 0).unwrap();
    assert_eq!(n.enter(OWNER, 1, 0, 100), Err(Error::Ceiling));
    assert_eq!(n.active(), None);
    assert_eq!(n.registry().entries().filter(|(_, a)| *a).count(), 0);
    assert_eq!(n.last_close(), Some(CloseReason::AdmissionFailed));
}
#[test]
fn clock_rollback_and_ttl_bounds_fail_closed() {
    let e = entries();
    let ceil = ceiling(&e);
    let mut n = Navigation::new(1, 42, &e, &ceil, 10).unwrap();
    assert_eq!(n.enter(OWNER, 1, 10, 0), Err(Error::Time));
    assert_eq!(n.enter(OWNER, 1, 10, MAX_VISIT_MS + 1), Err(Error::Time));
    let v = n.enter(OWNER, 1, 10, 20).unwrap();
    assert_eq!(
        n.preflight(BROWSER, v, req(v, "www.youtube.com", Purpose::Page), 9),
        Err(Error::Clock)
    );
    assert_eq!(n.active(), None);
    assert_eq!(n.last_close(), Some(CloseReason::ClockFault));
}
