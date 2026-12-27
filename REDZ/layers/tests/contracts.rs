use bmo_redz::{Direction, Error as R, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::{
    gate::{Error as G, Gateway},
    objects::Error as B,
    policy::{Class, Envelope, Error as P, Layer, Onion, Role},
};

const ROLES: [Role; 6] = [
    Role::Identity,
    Role::Application,
    Role::Object,
    Role::Destination,
    Role::Protocol,
    Role::Budget,
];
const ALL: u8 = 0x7f;
const PUBLIC: u8 = Class::Public.bit();
const OPAQUE: u8 = Class::OpaqueTls.bit();
fn key(d: Direction) -> Key {
    Key {
        direction: d,
        transport: Transport::Tcp,
        zone: Zone::Lab,
        port: 443,
        service: 8,
        principal: 42,
        peer: 43,
    }
}
fn env(bytes: u32, ms: u32, sessions: u16, ingress: u8, egress: u8) -> Envelope {
    let mut p = Policy::deny_all();
    for d in [Direction::Ingress, Direction::Egress] {
        p.insert(Rule {
            key: key(d),
            bytes,
            ms,
            sessions,
        })
        .unwrap();
    }
    Envelope::new(p, ingress, egress).unwrap()
}
fn layers() -> [Layer; 6] {
    core::array::from_fn(|i| Layer {
        role: ROLES[i],
        ceiling: env(1024, 1000, 8, ALL, ALL),
    })
}
fn owner() -> Envelope {
    env(512, 500, 2, ALL, ALL)
}
fn gateway() -> Gateway {
    Gateway::new(Onion::compose(&owner(), &layers()).unwrap(), 1, 0).unwrap()
}

#[test]
fn all_layers_cannot_expand_bytes() {
    let o = Onion::compose(&owner(), &layers()).unwrap();
    let r = o.rule(key(Direction::Egress)).unwrap();
    assert_eq!((r.bytes, r.ms, r.sessions), (512, 500, 2));
}
#[test]
fn minima_independent() {
    let mut l = layers();
    l[0].ceiling = env(32, 1000, 8, ALL, ALL);
    l[1].ceiling = env(1024, 50, 8, ALL, ALL);
    l[5].ceiling = env(1024, 1000, 1, ALL, ALL);
    let r = Onion::compose(&owner(), &l)
        .unwrap()
        .rule(key(Direction::Ingress))
        .unwrap();
    assert_eq!((r.bytes, r.ms, r.sessions), (32, 50, 1));
}
#[test]
fn deny_any_single_layer() {
    for i in 0..6 {
        let mut l = layers();
        l[i].ceiling = Envelope::new(Policy::deny_all(), ALL, ALL).unwrap();
        let o = Onion::compose(&owner(), &l).unwrap();
        assert!(o.rule(key(Direction::Egress)).is_none());
        assert_eq!(
            Onion::denial_mask(&owner(), &l, key(Direction::Egress), Class::Public),
            1 << (i + 1)
        );
    }
}
#[test]
fn exhaustive_deny_intersections() {
    for mask in 0..64 {
        let mut l = layers();
        for (i, x) in l.iter_mut().enumerate() {
            if mask & (1 << i) != 0 {
                x.ceiling = Envelope::new(Policy::deny_all(), ALL, ALL).unwrap();
            }
        }
        let o = Onion::compose(&owner(), &l).unwrap();
        assert_eq!(o.allowed(key(Direction::Ingress), Class::Public), mask == 0);
        assert_eq!(
            Onion::denial_mask(&owner(), &l, key(Direction::Ingress), Class::Public),
            mask << 1
        );
    }
}
#[test]
fn no_owner_no_grant() {
    let root = Envelope::new(Policy::deny_all(), ALL, ALL).unwrap();
    assert!(
        Onion::compose(&root, &layers())
            .unwrap()
            .rule(key(Direction::Ingress))
            .is_none()
    );
}
#[test]
fn duplicate_layer_rejected() {
    let mut l = layers();
    l[2].role = Role::Application;
    assert!(matches!(Onion::compose(&owner(), &l), Err(P::Order)));
}
#[test]
fn reordered_layer_rejected() {
    let mut l = layers();
    l.swap(0, 1);
    assert!(matches!(Onion::compose(&owner(), &l), Err(P::Order)));
}
#[test]
fn unknown_class_bits_rejected() {
    assert!(matches!(
        Envelope::new(Policy::deny_all(), 128, 0),
        Err(P::Mask)
    ));
}
#[test]
fn direction_separation() {
    let mut l = layers();
    l[3].ceiling = env(512, 500, 2, ALL, 0);
    let o = Onion::compose(&owner(), &l).unwrap();
    assert!(o.allowed(key(Direction::Ingress), Class::Public));
    assert!(!o.allowed(key(Direction::Egress), Class::Public));
}
#[test]
fn deny_tls_by_default() {
    let root = env(512, 500, 2, PUBLIC, PUBLIC);
    let o = Onion::compose(&root, &layers()).unwrap();
    assert!(!o.allowed(key(Direction::Egress), Class::OpaqueTls));
}
#[test]
fn tls_requires_every_gate() {
    for i in 0..6 {
        let mut l = layers();
        l[i].ceiling = env(512, 500, 2, ALL, PUBLIC);
        assert!(
            !Onion::compose(&owner(), &l)
                .unwrap()
                .allowed(key(Direction::Egress), Class::OpaqueTls)
        );
    }
    assert!(
        Onion::compose(&env(512, 500, 2, OPAQUE, OPAQUE), &layers())
            .unwrap()
            .allowed(key(Direction::Egress), Class::OpaqueTls)
    );
}
#[test]
fn hard_deny_sensitive_even_all_layers() {
    let o = Onion::compose(&owner(), &layers()).unwrap();
    for d in [Direction::Ingress, Direction::Egress] {
        for c in [
            Class::Private,
            Class::File,
            Class::Credential,
            Class::Clipboard,
        ] {
            assert!(!o.allowed(key(d), c));
        }
    }
}
#[test]
fn foreign_destination_absent() {
    let o = Onion::compose(&owner(), &layers()).unwrap();
    for n in [22, 80, 444, 8080] {
        assert!(
            o.rule(Key {
                port: n,
                ..key(Direction::Egress)
            })
            .is_none()
        );
    }
}
#[test]
fn byte_budget_property() {
    for a in [1, 32, 512, 1024] {
        for b in [1, 64, 512, 1024] {
            for c in [1, 128, 512, 1024] {
                let mut l = layers();
                l[0].ceiling = env(a, 1000, 8, ALL, ALL);
                l[3].ceiling = env(b, 1000, 8, ALL, ALL);
                l[5].ceiling = env(c, 1000, 8, ALL, ALL);
                assert_eq!(
                    Onion::compose(&owner(), &l)
                        .unwrap()
                        .rule(key(Direction::Egress))
                        .unwrap()
                        .bytes,
                    512.min(a).min(b).min(c)
                );
            }
        }
    }
}
#[test]
fn same_bytes_immutable() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let mut original = *b"packet";
    let h = g.store(k, Class::Public, &original).unwrap();
    original.fill(0);
    let mut s = g.open(k, h, 0).unwrap();
    let mut got = [0; 6];
    g.dispatch(&mut s, k, 3, 1, |x| got[..3].copy_from_slice(x))
        .unwrap();
    g.dispatch(&mut s, k, 3, 2, |x| got[3..].copy_from_slice(x))
        .unwrap();
    assert_eq!(&got, b"packet");
    assert_eq!(g.active(), 0);
}
#[test]
fn private_file_never_dispatched() {
    for c in [
        Class::File,
        Class::Credential,
        Class::Clipboard,
        Class::Private,
    ] {
        let mut g = gateway();
        let k = key(Direction::Egress);
        assert_eq!(g.store(k, c, b"secret"), Err(G::Denied));

        assert_eq!(g.active(), 0);
    }
}
#[test]
fn substitution_of_principal_denied() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    assert!(matches!(
        g.open(Key { principal: 99, ..k }, h, 0),
        Err(G::Denied)
    ));
}
#[test]
fn substitution_of_peer_denied() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    assert!(matches!(
        g.open(Key { peer: 99, ..k }, h, 0),
        Err(G::Denied)
    ));
}
#[test]
fn substitution_of_direction_denied() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    assert!(matches!(
        g.open(key(Direction::Ingress), h, 0),
        Err(G::Denied)
    ));
}
#[test]
fn foreign_dispatch_does_not_steal_credit() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    assert_eq!(
        g.dispatch(&mut s, Key { peer: 98, ..k }, 1, 1, |_| panic!()),
        Err(G::Denied)
    );
    assert_eq!(g.dispatch(&mut s, k, 1, 1, |x| x[0]), Ok(b'x'));
}
#[test]
fn one_shot_replay_denied() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    assert!(matches!(g.open(k, h, 0), Err(G::Object(B::Claimed))));
    g.dispatch(&mut s, k, 1, 1, |_| ()).unwrap();
    assert!(matches!(g.open(k, h, 2), Err(G::Object(B::Claimed))));
    assert_eq!(g.active(), 0);
}
#[test]
fn closed_session_cannot_reuse() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    g.close(&mut s, 1);
    assert_eq!(g.dispatch(&mut s, k, 1, 2, |_| panic!()), Err(G::Closed));
    assert!(matches!(g.open(k, h, 3), Err(G::Object(B::Claimed))));
}
#[test]
fn stale_handle_after_reuse() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"old").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    g.remove(h).unwrap();
    let h2 = g.store(k, Class::Public, b"new").unwrap();
    assert_ne!(h, h2);
    assert_eq!(
        g.dispatch(&mut s, k, 3, 1, |_| panic!()),
        Err(G::Object(B::Stale))
    );
    assert!(matches!(g.open(k, h, 2), Err(G::Object(B::Stale))));
}
#[test]
fn failed_budget_no_callback() {
    let mut l = layers();
    l[5].ceiling = env(2, 500, 2, ALL, ALL);
    let mut g = Gateway::new(Onion::compose(&owner(), &l).unwrap(), 1, 0).unwrap();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"four").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    assert_eq!(
        g.dispatch(&mut s, k, 3, 1, |_| panic!()),
        Err(G::Redz(R::Limit))
    );
    assert_eq!(g.dispatch(&mut s, k, 1, 2, |_| panic!()), Err(G::Closed));
}
#[test]
fn expired_no_callback() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    assert_eq!(
        g.dispatch(&mut s, k, 1, 500, |_| panic!()),
        Err(G::Redz(R::Expired))
    );
    assert_eq!(g.active(), 0);
}
#[test]
fn rollback_no_callback() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 10).unwrap();
    assert_eq!(
        g.dispatch(&mut s, k, 1, 9, |_| panic!()),
        Err(G::Redz(R::Clock))
    );
}
#[test]
fn zero_or_overrun_no_callback() {
    for n in [0, 2, usize::MAX] {
        let mut g = gateway();
        let k = key(Direction::Egress);
        let h = g.store(k, Class::Public, b"x").unwrap();
        let mut s = g.open(k, h, 0).unwrap();
        assert_eq!(g.dispatch(&mut s, k, n, 0, |_| panic!()), Err(G::Bounds));
    }
}
#[test]
fn revoke_epoch_both_planes() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    let h = g.store(k, Class::Public, b"x").unwrap();
    let mut s = g.open(k, h, 0).unwrap();
    g.revoke(2).unwrap();
    assert_eq!(g.active(), 0);
    assert_eq!(
        g.dispatch(&mut s, k, 1, 2, |_| panic!()),
        Err(G::Object(B::Stale))
    );
    assert!(matches!(g.open(k, h, 2), Err(G::Object(B::Stale))));
    assert!(g.revoke(2).is_err());
}
#[test]
fn bounded_bank() {
    let mut g = gateway();
    let k = key(Direction::Egress);
    assert_eq!(g.store(k, Class::Public, b""), Err(G::Object(B::Bounds)));
    assert_eq!(
        g.store(k, Class::Public, &[0; 513]),
        Err(G::Object(B::Bounds))
    );
    for _ in 0..8 {
        g.store(k, Class::Public, b"x").unwrap();
    }
    assert_eq!(g.store(k, Class::Public, b"x"), Err(G::Object(B::Full)));
}
#[test]
fn sessions_minimum() {
    let mut l = layers();
    l[5].ceiling = env(512, 500, 1, ALL, ALL);
    let mut g = Gateway::new(Onion::compose(&owner(), &l).unwrap(), 1, 0).unwrap();
    let k = key(Direction::Egress);
    let a = g.store(k, Class::Public, b"a").unwrap();
    let b = g.store(k, Class::Public, b"b").unwrap();
    let mut s = g.open(k, a, 0).unwrap();
    assert!(matches!(g.open(k, b, 0), Err(G::Redz(R::Limit))));
    g.close(&mut s, 1);
    assert!(g.open(k, b, 2).is_ok());
}

#[test]
fn egress_disabled_before_buffer_copy() {
    let root = env(512, 500, 2, PUBLIC, 0);
    let mut g = Gateway::new(Onion::compose(&root, &layers()).unwrap(), 1, 0).unwrap();
    assert_eq!(
        g.store(key(Direction::Egress), Class::Public, b"out"),
        Err(G::Denied)
    );
    let h = g
        .store(key(Direction::Ingress), Class::Public, b"in")
        .unwrap();
    let mut s = g.open(key(Direction::Ingress), h, 0).unwrap();
    assert_eq!(
        g.dispatch(&mut s, key(Direction::Ingress), 2, 1, |b| [b[0], b[1]]),
        Ok(*b"in")
    );
}
