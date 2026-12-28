use bmo_redz::{Direction, Key, Transport, Zone};
use bmo_redz_console::{
    Command, Console, Error, HOST, Origin, Status, exact_origin, parse, parse_cells,
};
use bmo_redz_layers::policy::Class;
use bmo_redz_routes::{Attestation, Endpoint, Error as R, Kind, ObservedLink, OwnerRoute, Scope};
use core::net::{IpAddr, Ipv4Addr};
const OWNER: Origin = Origin::Owner(1);
const GUARD: Origin = Origin::Guardian(2);
const TLS: Origin = Origin::TlsVerifier(3);
fn c() -> Console {
    Console::new(1, 2, 3).unwrap()
}
fn fixture() -> (OwnerRoute, Attestation, ObservedLink) {
    // Pure numeric test label; no socket ever connects to this address.
    let endpoint = Endpoint {
        address: IpAddr::V4(Ipv4Addr::new(93, 184, 216, 34)),
        port: 443,
        transport: Transport::Tcp,
    };
    let key = Key {
        direction: Direction::Egress,
        transport: Transport::Tcp,
        zone: Zone::Internet,
        port: 443,
        service: 8,
        principal: 42,
        peer: 43,
    };
    (
        OwnerRoute {
            scope: Scope::RemoteOnly,
            target: key,
            class: Class::OpaqueTls,
            relay_id: 9,
            endpoint,
            attempts: 1,
            ms: 5000,
        },
        Attestation {
            id: 9,
            generation: 3,
            kind: Kind::RemoteRelay,
            endpoint,
            identity_verified: true,
            distinct_remote_egress: true,
            inner_tcp: true,
            inner_udp: false,
        },
        ObservedLink {
            id: 9,
            generation: 3,
            endpoint,
            healthy: true,
        },
    )
}
fn ready() -> (Console, ObservedLink) {
    let mut c = c();
    let (p, a, l) = fixture();
    let epoch = c.execute(OWNER, Command::Allow).unwrap().epoch;
    c.attach_route(GUARD, epoch, p, a, 0).unwrap();
    (c, l)
}
#[test]
fn exact_alias() {
    assert_eq!(parse(b"redz permitir youtube"), Ok(Command::Allow));
    assert_eq!(parse(b"redz ver youtube"), Ok(Command::View));
    assert_eq!(parse(b"redz estado youtube"), Ok(Command::Status));
    assert_eq!(parse(b"redz bloquear youtube"), Ok(Command::Block));
}
#[test]
fn rejects_other_aliases() {
    for v in [
        b"redz permitir youtube.com".as_slice(),
        b"redz permitir YouTube",
        b"redz permitir youtube.evil",
        b"redz permitir *",
        b"redz permitir youtube google",
        b"redz permitir https://www.youtube.com",
    ] {
        assert_eq!(parse(v), Err(Error::Site));
    }
}
#[test]
fn refuses_injection() {
    for v in [
        b"redz permitir youtube\nredz permitir otro".as_slice(),
        b"redz permitir youtube\0",
        b"redz\tpermitir youtube",
        b"redz permitir youtube\r",
        b"redz permitir youtube;",
    ] {
        assert!(parse(v).is_err());
    }
}
#[test]
fn command_bound() {
    assert_eq!(parse(&[b'x'; 97]), Err(Error::Syntax));
    assert_eq!(parse(b""), Err(Error::Syntax));
}
#[test]
fn input_cells() {
    let line = "redz permitir youtube".encode_utf16().collect::<Vec<_>>();
    assert_eq!(parse_cells(&line), Ok(Command::Allow));
    let mut v = line;
    v[18] = 0x0443;
    assert!(parse_cells(&v).is_err());
}
#[test]
fn only_origin() {
    assert!(exact_origin(b"https", HOST, 443));
    for host in [
        b"youtube.com".as_slice(),
        b"www.youtube.com.evil",
        b"fake-www.youtube.com",
        b"www.youtube.com.",
        b"www.youtube.com@evil",
        b"www.youtub%65.com",
        b"www.youtube.com\\evil",
        b"127.0.0.1",
        b"WWW.YOUTUBE.COM",
    ] {
        assert!(!exact_origin(b"https", host, 443));
    }
    assert!(!exact_origin(b"http", HOST, 443));
    assert!(!exact_origin(b"https", HOST, 80));
}
#[test]
fn owner_only() {
    let mut c = c();
    for o in [
        Origin::Network,
        Origin::Guardian(2),
        Origin::TlsVerifier(3),
        Origin::Owner(5),
    ] {
        assert_eq!(c.execute(o, Command::Allow), Err(Error::Origin));
    }
    assert_eq!(c.status(), Status::Blocked);
}
#[test]
fn allow_is_not_route() {
    let mut c = c();
    let r = c.execute(OWNER, Command::Allow).unwrap();
    assert_eq!(r.status, Status::WaitingRelay);
    assert_eq!(c.execute(OWNER, Command::Allow).unwrap().epoch, r.epoch);
    assert_eq!(
        c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>),
        Err(Error::Blocked)
    );
}
#[test]
fn local_relay_refused() {
    let mut c = c();
    let (p, mut a, _) = fixture();
    let e = c.execute(OWNER, Command::Allow).unwrap().epoch;
    a.kind = Kind::LocalRelay;
    assert_eq!(
        c.attach_route(GUARD, e, p, a, 0),
        Err(Error::Route(R::LocalRelay))
    );
    assert_eq!(c.status(), Status::WaitingRelay);
}
#[test]
fn no_guardian_no_route() {
    let mut c = c();
    let (p, a, _) = fixture();
    let e = c.execute(OWNER, Command::Allow).unwrap().epoch;
    assert_eq!(c.attach_route(OWNER, e, p, a, 0), Err(Error::Origin));
}
#[test]
fn stale_owner_epoch() {
    let mut c = c();
    let (p, a, _) = fixture();
    let e = c.execute(OWNER, Command::Allow).unwrap().epoch;
    c.execute(OWNER, Command::Block).unwrap();
    c.execute(OWNER, Command::Allow).unwrap();
    assert_eq!(c.attach_route(GUARD, e, p, a, 0), Err(Error::Stale));
}
#[test]
fn wrong_route_target() {
    let mut c = c();
    let (mut p, a, _) = fixture();
    let e = c.execute(OWNER, Command::Allow).unwrap().epoch;
    p.target.peer = 999;
    assert_eq!(c.attach_route(GUARD, e, p, a, 0), Err(Error::Site));
}
#[test]
fn blocked_site_no_route() {
    let mut c = c();
    let (p, a, _) = fixture();
    assert_eq!(c.attach_route(GUARD, 1, p, a, 0), Err(Error::Blocked));
}
#[test]
fn no_tls_no_payload() {
    let (mut c, l) = ready();
    let (lease, ep) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    assert_eq!(ep, l.endpoint);
    assert_eq!(c.status(), Status::Handshake);
    assert_eq!(c.application(GUARD, lease, HOST, l, 2), Err(Error::Tls));
}
#[test]
fn no_wrong_hostname() {
    let (mut c, l) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    assert_eq!(
        c.confirm_tls(TLS, lease, b"www.youtube.com.evil", true, true),
        Err(Error::Tls)
    );
    assert_eq!(c.application(GUARD, lease, HOST, l, 2), Err(Error::Stale));
}
#[test]
fn tls_failure_closed() {
    for (chain, time) in [(false, true), (true, false), (false, false)] {
        let (mut c, l) = ready();
        let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
        assert_eq!(
            c.confirm_tls(TLS, lease, HOST, chain, time),
            Err(Error::Tls)
        );
        assert_eq!(c.application(GUARD, lease, HOST, l, 2), Err(Error::Stale));
        assert_eq!(c.status(), Status::WaitingRelay);
    }
}
#[test]
fn forged_tls_verifier_refused() {
    let (mut c, _) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    assert_eq!(
        c.confirm_tls(Origin::Network, lease, HOST, true, true),
        Err(Error::Origin)
    );
    assert_eq!(c.status(), Status::Handshake);
}
#[test]
fn exact_good_path() {
    let (mut c, l) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    c.confirm_tls(TLS, lease, HOST, true, true).unwrap();
    assert_eq!(c.application(GUARD, lease, HOST, l, 2), Ok(()));
    assert_eq!(c.status(), Status::Verified);
}
#[test]
fn block_revokes_epoch() {
    let (mut c, l) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    c.confirm_tls(TLS, lease, HOST, true, true).unwrap();
    c.execute(OWNER, Command::Block).unwrap();
    assert_eq!(c.application(GUARD, lease, HOST, l, 2), Err(Error::Stale));
    assert_eq!(c.status(), Status::Blocked);
}
#[test]
fn no_fallback_after_loss() {
    let (mut c, l) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    c.confirm_tls(TLS, lease, HOST, true, true).unwrap();
    c.lost(GUARD, lease, 2).unwrap();
    assert_eq!(c.application(GUARD, lease, HOST, l, 3), Err(Error::Stale));
    assert_eq!(
        c.begin(GUARD, b"https", HOST, 443, 3, Ok::<_, ()>),
        Err(Error::Blocked)
    );
    let (p, a, _) = fixture();
    assert_eq!(c.attach_route(GUARD, c.epoch(), p, a, 3), Err(Error::Busy));
}
#[test]
fn wrong_link_closes() {
    let (mut c, mut l) = ready();
    let (lease, _) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).unwrap();
    c.confirm_tls(TLS, lease, HOST, true, true).unwrap();
    l.id = 666;
    assert_eq!(
        c.application(GUARD, lease, HOST, l, 2),
        Err(Error::Route(R::Path))
    );
    assert_eq!(c.status(), Status::WaitingRelay);
}
#[test]
fn no_callback_wrong_origin() {
    let (mut c, _) = ready();
    assert_eq!(
        c.begin(
            GUARD,
            b"https",
            b"www.youtube.com.evil",
            443,
            1,
            |_| -> Result<(), ()> { panic!() }
        ),
        Err(Error::Site)
    );
}
#[test]
fn host_decode_mutations() {
    for i in 0..HOST.len() {
        for b in 0..8 {
            let mut h = HOST.to_vec();
            h[i] ^= 1 << b;
            assert!(!exact_origin(b"https", &h, 443));
        }
    }
}

#[test]
fn system_queries_are_read_only_and_revoke_denies() {
    let mut c = c();
    let permitted = c
        .execute(OWNER, parse(b"redz permitir youtube").unwrap())
        .unwrap();
    for (line, expected) in [
        (b"redz red".as_slice(), Command::Network),
        (b"redz permisos".as_slice(), Command::Permissions),
        (b"redz verificar".as_slice(), Command::Verify),
    ] {
        assert_eq!(parse(line), Ok(expected));
        assert_eq!(c.execute(OWNER, expected).unwrap(), permitted);
        assert_eq!(c.execute(Origin::Network, expected), Err(Error::Origin));
    }
    assert_eq!(parse(b"redz revocar"), Ok(Command::Block));
    let stopped = c.execute(OWNER, parse(b"redz revocar").unwrap()).unwrap();
    assert_eq!(stopped.status, Status::Blocked);
    assert_eq!(stopped.epoch, permitted.epoch + 1);
    assert!(parse(b"redz revocar *").is_err());
    assert!(parse(b"redz red permiso").is_err());
}
