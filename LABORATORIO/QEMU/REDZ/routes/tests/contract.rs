use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::policy::{Class, Envelope, Layer, Onion, Role};
use bmo_redz_routes::{
    Attestation, Endpoint, Error, Kind, ObservedLink, OwnerRoute, RouteGuard, Scope, State,
};
use core::net::{IpAddr, Ipv4Addr, Ipv6Addr};
fn game() -> Key {
    Key {
        direction: Direction::Egress,
        transport: Transport::Udp,
        zone: Zone::Internet,
        port: 27015,
        service: 9,
        principal: 42,
        peer: 77,
    }
}
fn onion(k: Key) -> Onion {
    let mut p = Policy::deny_all();
    p.insert(Rule {
        key: k,
        bytes: 1024,
        ms: 500,
        sessions: 1,
    })
    .unwrap();
    let e = Envelope::new(p, 0x7f, 0x7f).unwrap();
    let roles = [
        Role::Identity,
        Role::Application,
        Role::Object,
        Role::Destination,
        Role::Protocol,
        Role::Budget,
    ];
    let layers = core::array::from_fn(|i| Layer {
        role: roles[i],
        ceiling: e.clone(),
    });
    Onion::compose(&e, &layers).unwrap()
}
fn endpoint() -> Endpoint {
    Endpoint {
        address: IpAddr::V4(Ipv4Addr::new(10, 0, 2, 100)),
        port: 443,
        transport: Transport::Tcp,
    }
}
fn fixture() -> (OwnerRoute, Attestation, ObservedLink, Onion) {
    let ep = endpoint();
    let k = game();
    (
        OwnerRoute {
            scope: Scope::Lab,
            target: k,
            class: Class::Public,
            relay_id: 9,
            endpoint: ep,
            attempts: 2,
            ms: 500,
        },
        Attestation {
            id: 9,
            generation: 2,
            kind: Kind::LabRelay,
            endpoint: ep,
            identity_verified: true,
            distinct_remote_egress: false,
            inner_tcp: true,
            inner_udp: true,
        },
        ObservedLink {
            id: 9,
            generation: 2,
            endpoint: ep,
            healthy: true,
        },
        onion(k),
    )
}
#[test]
fn exact_relay_only() {
    let (p, a, l, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    assert!(g.is_lab());
    let t = g.open(game(), Class::Public, 0).unwrap();
    assert_eq!(
        g.dial(&t, game(), Class::Public, 1, Ok::<_, ()>),
        Ok(endpoint())
    );
    assert_eq!(g.check(&t, game(), Class::Public, l, 2), Ok(()));
}
#[test]
fn rejects_direct_endpoint() {
    let (p, a, mut l, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    g.dial(&t, game(), Class::Public, 1, Ok::<_, ()>).unwrap();
    l.endpoint.address = IpAddr::V4(Ipv4Addr::new(10, 0, 2, 2));
    assert_eq!(g.check(&t, game(), Class::Public, l, 1), Err(Error::Path));
}
#[test]
fn no_fallback_after_loss() {
    let (p, a, mut l, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    g.dial(&t, game(), Class::Public, 1, Ok::<_, ()>).unwrap();
    l.healthy = false;
    assert_eq!(
        g.check(&t, game(), Class::Public, l, 2),
        Err(Error::Blocked)
    );
    assert_eq!(g.state(), State::Blocked);
    assert_eq!(g.open(game(), Class::Public, 3), Err(Error::Blocked));
    assert_eq!(
        g.dial(&t, game(), Class::Public, 3, |_| -> Result<(), ()> {
            panic!()
        }),
        Err(Error::Blocked)
    );
}
#[test]
fn failed_dial_closes() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    assert_eq!(
        g.dial(&t, game(), Class::Public, 1, |_| Err::<(), _>(())),
        Err(Error::Blocked)
    );
    assert_eq!(g.open(game(), Class::Public, 2), Err(Error::Blocked));
}
#[test]
fn dial_once() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    g.dial(&t, game(), Class::Public, 0, Ok::<_, ()>).unwrap();
    assert_eq!(
        g.dial(&t, game(), Class::Public, 1, |_| -> Result<(), ()> {
            panic!()
        }),
        Err(Error::Ticket)
    );
}
#[test]
fn check_before_dial() {
    let (p, a, l, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    assert_eq!(g.check(&t, game(), Class::Public, l, 0), Err(Error::Path));
}
#[test]
fn rejects_dns_stun_and_other_udp() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    for port in [53, 3478, 27016, 443] {
        assert_eq!(
            g.open(Key { port, ..game() }, Class::Public, 0),
            Err(Error::Policy)
        );
    }
    assert_eq!(g.attempts(), 0);
}
#[test]
fn local_relay_not_ip_mask() {
    let (p, mut a, _, o) = fixture();
    a.kind = Kind::LocalRelay;
    assert!(matches!(
        RouteGuard::new(p, a, &o, 0),
        Err(Error::LocalRelay)
    ));
}
#[test]
fn lab_not_production() {
    let (mut p, a, _, o) = fixture();
    p.scope = Scope::RemoteOnly;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Scope)));
}
#[test]
fn false_remote_egress() {
    let (mut p, mut a, _, o) = fixture();
    p.scope = Scope::RemoteOnly;
    a.kind = Kind::RemoteRelay;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Scope)));
}
#[test]
fn local_address_cannot_claim_remote() {
    let (mut p, mut a, _, o) = fixture();
    p.scope = Scope::RemoteOnly;
    a.kind = Kind::RemoteRelay;
    a.distinct_remote_egress = true;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Scope)));
}
#[test]
fn unverified_identity() {
    let (p, mut a, _, o) = fixture();
    a.identity_verified = false;
    assert!(matches!(
        RouteGuard::new(p, a, &o, 0),
        Err(Error::Unverified)
    ));
}
#[test]
fn game_udp_needs_udp_inner() {
    let (p, mut a, _, o) = fixture();
    a.inner_udp = false;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Protocol)));
}
#[test]
fn remote_unicast_validation() {
    for addr in [
        IpAddr::V4(Ipv4Addr::LOCALHOST),
        IpAddr::V4(Ipv4Addr::new(192, 168, 1, 1)),
        IpAddr::V4(Ipv4Addr::new(100, 64, 1, 2)),
        IpAddr::V6(Ipv6Addr::LOCALHOST),
        IpAddr::V6(Ipv6Addr::new(0x2001, 0xdb8, 0, 0, 0, 0, 0, 1)),
        IpAddr::V6(Ipv6Addr::new(0, 0, 0, 0, 0, 0xffff, 0xc0a8, 1)),
    ] {
        let (mut p, mut a, _, o) = fixture();
        p.scope = Scope::RemoteOnly;
        a.kind = Kind::RemoteRelay;
        a.distinct_remote_egress = true;
        p.endpoint.address = addr;
        a.endpoint = p.endpoint;
        assert!(RouteGuard::new(p, a, &o, 0).is_err());
    }
}
#[test]
fn endpoint_mismatch() {
    let (p, mut a, _, o) = fixture();
    a.endpoint.port = 444;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Invalid)));
}
#[test]
fn mismatched_generation() {
    let (p, a, mut l, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let t = g.open(game(), Class::Public, 0).unwrap();
    g.dial(&t, game(), Class::Public, 1, Ok::<_, ()>).unwrap();
    l.generation += 1;
    assert_eq!(g.check(&t, game(), Class::Public, l, 1), Err(Error::Path));
}
#[test]
fn no_infinite_attempts() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    for i in 0..2 {
        let t = g.open(game(), Class::Public, i).unwrap();
        g.close(&t, i).unwrap();
    }
    assert_eq!(g.open(game(), Class::Public, 2), Err(Error::Attempts));
    assert_eq!(g.open(game(), Class::Public, 3), Err(Error::Blocked));
}
#[test]
fn stale_ticket_after_close() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let old = g.open(game(), Class::Public, 0).unwrap();
    g.close(&old, 1).unwrap();
    let _new = g.open(game(), Class::Public, 2).unwrap();
    assert_eq!(
        g.dial(&old, game(), Class::Public, 2, |_| -> Result<(), ()> {
            panic!()
        }),
        Err(Error::Ticket)
    );
}
#[test]
fn expires() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    assert_eq!(g.open(game(), Class::Public, 500), Err(Error::Expired));
    assert_eq!(g.state(), State::Blocked);
}
#[test]
fn rollback_closed() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 100).unwrap();
    assert_eq!(g.open(game(), Class::Public, 99), Err(Error::Clock));
    assert_eq!(g.state(), State::Blocked);
}
#[test]
fn time_cannot_expand_owner() {
    let (mut p, a, _, o) = fixture();
    p.ms = 501;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Invalid)));
}
#[test]
fn no_sensitive_label() {
    let (mut p, a, _, o) = fixture();
    p.class = Class::Credential;
    assert!(matches!(RouteGuard::new(p, a, &o, 0), Err(Error::Policy)));
}
#[test]
fn exactly_one_active_ticket() {
    let (p, a, _, o) = fixture();
    let mut g = RouteGuard::new(p, a, &o, 0).unwrap();
    let _ = g.open(game(), Class::Public, 0).unwrap();
    assert_eq!(g.open(game(), Class::Public, 1), Err(Error::Busy));
}
