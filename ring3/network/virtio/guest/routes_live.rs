// Q35-only route policy demonstration. Synthetic game target, TCP lab relay.
// No game server, external address or real IP privacy claim.
#![no_std]
mod net_device;
use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::policy::{Class, Envelope, Layer, Onion, Role};
use bmo_redz_routes::{
    Attestation, Endpoint, Error, Kind, ObservedLink, OwnerRoute, RouteGuard, Scope,
};
use core::net::{IpAddr, Ipv4Addr};
use net_device::Nic;
use smoltcp::{
    iface::{Config, Interface, SocketSet},
    socket::tcp,
    time::Instant,
    wire::{EthernetAddress, IpAddress, IpCidr},
};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
fn cycles() -> u64 {
    unsafe { core::arch::x86_64::_rdtsc() }
}
const GAME: Key = Key {
    direction: Direction::Egress,
    transport: Transport::Udp,
    zone: Zone::Lab,
    port: 27015,
    service: 9,
    principal: 42,
    peer: 77,
};
const OUTER: Endpoint = Endpoint {
    address: IpAddr::V4(Ipv4Addr::new(10, 0, 2, 100)),
    port: 443,
    transport: Transport::Tcp,
};
fn guard() -> Option<RouteGuard> {
    let mut p = Policy::deny_all();
    p.insert(Rule {
        key: GAME,
        sessions: 1,
        bytes: 1024,
        ms: 5000,
    })
    .ok()?;
    let e = Envelope::new(p, 0x7f, 0x7f).ok()?;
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
    let o = Onion::compose(&e, &layers).ok()?;
    RouteGuard::new(
        OwnerRoute {
            scope: Scope::Lab,
            target: GAME,
            class: Class::Public,
            relay_id: 9,
            endpoint: OUTER,
            attempts: 1,
            ms: 5000,
        },
        Attestation {
            id: 9,
            generation: 2,
            kind: Kind::LabRelay,
            endpoint: OUTER,
            identity_verified: true,
            distinct_remote_egress: false,
            inner_tcp: true,
            inner_udp: true,
        },
        &o,
        0,
    )
    .ok()
}
fn run(mode: u64) -> Option<u64> {
    let mut nic = Nic::open()?;
    let mut cfg = Config::new(EthernetAddress(nic.mac()).into());
    cfg.random_seed = 0x123456;
    let start = cycles();
    let mut iface = Interface::new(cfg, &mut nic, Instant::from_millis(0));
    let mut ok = false;
    iface.update_ip_addrs(|ips| {
        ok = ips
            .push(IpCidr::new(IpAddress::v4(10, 0, 2, 15), 24))
            .is_ok();
    });
    if !ok {
        return None;
    }
    let (mut rx, mut tx) = ([0u8; 1024], [0u8; 1024]);
    let mut storage = [Default::default()];
    let mut sockets = SocketSet::new(&mut storage[..]);
    let sh = sockets.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut rx[..]),
        tcp::SocketBuffer::new(&mut tx[..]),
    ));
    let mut g = guard()?;
    let ticket = g.open(GAME, Class::Public, 0).ok()?;
    if mode == 4 {
        // Deliberate bypass attempt by the test client to a local synthetic
        // canary, never a public host. QEMU restrict must deny it physically.
        sockets
            .get_mut::<tcp::Socket>(sh)
            .connect(iface.context(), (IpAddress::v4(10, 0, 2, 2), 8444), 49152)
            .ok()?;
    } else {
        let endpoint = g.dial(&ticket, GAME, Class::Public, 0, Ok::<_, ()>).ok()?;
        let IpAddr::V4(ip) = endpoint.address else {
            return None;
        };
        let [a, b, c, d] = ip.octets();
        sockets
            .get_mut::<tcp::Socket>(sh)
            .connect(
                iface.context(),
                (IpAddress::v4(a, b, c, d), endpoint.port),
                49152,
            )
            .ok()?;
    }
    let link = ObservedLink {
        id: 9,
        generation: 2,
        endpoint: OUTER,
        healthy: true,
    };
    let mut sent = false;
    let mut response = [0; 4];
    let mut len = 0;
    for _ in 0..30_000_000u32 {
        let now = cycles().wrapping_sub(start) / 1_000_000;
        if now >= 3000 {
            sockets.get_mut::<tcp::Socket>(sh).abort();
            if mode == 3 && !sent {
                g.lost(&ticket, now).ok()?;
                if g.open(GAME, Class::Public, now + 1) != Err(Error::Blocked) {
                    return None;
                }
                return Some(0xc3000000);
            }
            if mode == 4 && !sent {
                return Some(0xc4000000);
            }
            return None;
        }
        if !nic.healthy() {
            return None;
        }
        iface.poll(Instant::from_millis(now as i64), &mut nic, &mut sockets);
        let s = sockets.get_mut::<tcp::Socket>(sh);
        if s.state() == tcp::State::Established && !sent {
            if mode != 1 {
                return None;
            }
            g.check(&ticket, GAME, Class::Public, link, now).ok()?;
            if s.send_slice(b"BMO!").ok()? != 4 {
                return None;
            }
            sent = true;
        }
        if sent && s.can_recv() {
            let n = s.recv_slice(&mut response[len..]).ok()?;
            len += n;
            if len == 4 {
                if response != *b"ACK!" {
                    return None;
                }
                g.lost(&ticket, now).ok()?;
                if g.open(GAME, Class::Public, now + 1) != Err(Error::Blocked)
                    || g.check(&ticket, GAME, Class::Public, link, now + 1) != Err(Error::Blocked)
                {
                    return None;
                }
                s.close();
            }
        }
        if len == 4
            && s.send_queue() == 0
            && matches!(
                s.state(),
                tcp::State::Closed | tcp::State::TimeWait | tcp::State::FinWait2
            )
        {
            return Some(0xc1000004);
        }
        core::hint::spin_loop();
    }
    None
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    let w = run(mode).unwrap_or(0xdead);
    if net_device::reset() { w } else { 0xbeef }
}
