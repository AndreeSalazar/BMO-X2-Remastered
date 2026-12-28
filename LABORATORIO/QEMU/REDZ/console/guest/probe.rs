// QEMU CPL3 command adapter uses existing BMO text-field code, not a shell.
#![no_std]
#[path = "../../../ring3/input/text/src/field.rs"]
#[allow(dead_code)]
mod field;
#[path = "../../../ring3/input/text/src/keyboard.rs"]
#[allow(dead_code)]
mod keyboard;
use bmo_redz::{Direction, Key, Transport, Zone};
use bmo_redz_console::{Command, Console, Error, HOST, Origin, Status, exact_origin, parse_cells};
use bmo_redz_layers::policy::Class;
use bmo_redz_routes::{Attestation, Endpoint, Error as R, Kind, ObservedLink, OwnerRoute, Scope};
use core::net::{IpAddr, Ipv4Addr};
use field::{Field, SIZE};
use keyboard::TextEvent;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
const OWNER: Origin = Origin::Owner(1);
const GUARD: Origin = Origin::Guardian(2);
const TLS: Origin = Origin::TlsVerifier(3);
fn typed(text: &str) -> Result<Command, Error> {
    let mut f = Field {
        cells: [0; SIZE],
        len: 0,
        at: 0,
        anchor: 0,
    };
    if text.chars().count() > SIZE {
        return Err(Error::Syntax);
    }
    for ch in text.chars() {
        f.event(TextEvent::Insert(ch));
    }
    parse_cells(&f.cells[..usize::from(f.len)])
}
fn fixture() -> (OwnerRoute, Attestation, ObservedLink) {
    // Numeric remote endpoint label for test only; no sockets.
    let ep = Endpoint {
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
            endpoint: ep,
            attempts: 1,
            ms: 5000,
        },
        Attestation {
            id: 9,
            generation: 3,
            kind: Kind::RemoteRelay,
            endpoint: ep,
            identity_verified: true,
            distinct_remote_egress: true,
            inner_tcp: true,
            inner_udp: false,
        },
        ObservedLink {
            id: 9,
            generation: 3,
            endpoint: ep,
            healthy: true,
        },
    )
}
fn run(mode: u64) -> Option<u64> {
    let mut c = Console::new(1, 2, 3).ok()?;
    if c.execute(OWNER, typed("redz estado youtube").ok()?)
        .ok()?
        .status
        != Status::Blocked
    {
        return None;
    }
    if mode == 2 {
        if typed("redz permitir youtube.com.evil") != Err(Error::Site)
            || typed("redz permitir Youtube") != Err(Error::Site)
            || c.execute(Origin::Network, Command::Allow) != Err(Error::Origin)
            || exact_origin(b"https", b"www.youtube.com.evil", 443)
        {
            return None;
        }
        return Some(0x200);
    }
    let e = c
        .execute(OWNER, typed("redz permitir youtube").ok()?)
        .ok()?;
    if e.status != Status::WaitingRelay
        || c.begin(GUARD, b"https", HOST, 443, 0, Ok::<_, ()>) != Err(Error::Blocked)
    {
        return None;
    }
    if mode == 1 {
        if c.execute(OWNER, typed("redz bloquear youtube").ok()?)
            .ok()?
            .status
            != Status::Blocked
        {
            return None;
        }
        return Some(0x13f);
    }
    let (p, mut a, l) = fixture();
    if mode == 3 {
        a.kind = Kind::LocalRelay;
        a.distinct_remote_egress = false;
        if c.attach_route(GUARD, e.epoch, p, a, 0) != Err(Error::Route(R::LocalRelay)) {
            return None;
        }
        return Some(0x300);
    }
    c.attach_route(GUARD, e.epoch, p, a, 0).ok()?;
    let (lease, ep) = c.begin(GUARD, b"https", HOST, 443, 1, Ok::<_, ()>).ok()?;
    if ep != l.endpoint || c.application(GUARD, lease, HOST, l, 2) != Err(Error::Tls) {
        return None;
    }
    if mode == 5 {
        if c.confirm_tls(TLS, lease, b"www.youtube.com.evil", true, true) != Err(Error::Tls)
            || c.application(GUARD, lease, HOST, l, 2) != Err(Error::Stale)
        {
            return None;
        }
        return Some(0x400);
    }
    if mode != 4 {
        return None;
    }
    c.confirm_tls(TLS, lease, HOST, true, true).ok()?;
    c.application(GUARD, lease, HOST, l, 2).ok()?;
    c.execute(OWNER, typed("redz bloquear youtube").ok()?)
        .ok()?;
    if c.application(GUARD, lease, HOST, l, 3) != Err(Error::Stale) {
        return None;
    }
    Some(0x500)
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    run(mode).unwrap_or(0xdead)
}
