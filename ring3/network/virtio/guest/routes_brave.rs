// Brave CONNECT denial after remote-only route check, Q35 lab.
#![no_std]
mod net_device;
use bmo_red_tunnel::Connect;
use bmo_redz::{Direction, Key, Policy, Rule, Transport, Zone};
use bmo_redz_layers::policy::{Class, Envelope, Layer, Onion, Role};
use bmo_redz_routes::{Attestation, Endpoint, Error, Kind, OwnerRoute, RouteGuard, Scope};
use core::net::{IpAddr, Ipv4Addr};
use net_device::Nic;
use smoltcp::{
    iface::{Config, Interface, SocketSet},
    socket::tcp,
    time::Instant,
    wire::{EthernetAddress, IpAddress, IpCidr},
};
#[unsafe(no_mangle)]
static mut NET_READY: u64 = 0;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
fn cycles() -> u64 {
    unsafe { core::arch::x86_64::_rdtsc() }
}
const DENIED: &[u8] = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
fn remote_required() -> Option<()> {
    let key = Key {
        direction: Direction::Egress,
        transport: Transport::Tcp,
        zone: Zone::Internet,
        port: 443,
        service: 8,
        principal: 42,
        peer: 43,
    };
    let mut p = Policy::deny_all();
    p.insert(Rule {
        key,
        sessions: 1,
        bytes: 1024,
        ms: 5000,
    })
    .ok()?;
    let env = Envelope::new(p, Class::OpaqueTls.bit(), Class::OpaqueTls.bit()).ok()?;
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
        ceiling: env.clone(),
    });
    let onion = Onion::compose(&env, &layers).ok()?;
    let endpoint = Endpoint {
        address: IpAddr::V4(Ipv4Addr::new(10, 0, 2, 100)),
        port: 443,
        transport: Transport::Tcp,
    };
    let result = RouteGuard::new(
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
            generation: 1,
            kind: Kind::LocalRelay,
            endpoint,
            identity_verified: true,
            distinct_remote_egress: false,
            inner_tcp: true,
            inner_udp: false,
        },
        &onion,
        0,
    );
    if matches!(result, Err(Error::LocalRelay)) {
        Some(())
    } else {
        None
    }
}
fn run() -> Option<u64> {
    let mut nic = Nic::open()?;
    let mut cfg = Config::new(EthernetAddress(nic.mac()).into());
    cfg.random_seed = 0x13579;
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
    let (mut rx, mut tx) = ([0; 4096], [0; 512]);
    let mut storage = [Default::default()];
    let mut sockets = SocketSet::new(&mut storage[..]);
    let sh = sockets.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut rx[..]),
        tcp::SocketBuffer::new(&mut tx[..]),
    ));
    sockets.get_mut::<tcp::Socket>(sh).listen(8080).ok()?;
    unsafe {
        core::ptr::write_volatile(&raw mut NET_READY, 0x5245445a);
    }
    let mut head = Connect::new();
    let mut denied = false;
    for _ in 0..100_000_000u32 {
        let now = cycles().wrapping_sub(start) / 1_000_000;
        if now >= 30000 || !nic.healthy() {
            return None;
        }
        iface.poll(Instant::from_millis(now as i64), &mut nic, &mut sockets);
        let s = sockets.get_mut::<tcp::Socket>(sh);
        if s.can_recv() && !denied {
            if s.remote_endpoint()?.addr != IpAddress::v4(10, 0, 2, 2) {
                return None;
            }
            let mut part = [0; 256];
            let n = s.recv_slice(&mut part).ok()?;
            if n == 0 {
                continue;
            }
            if head.feed(&part[..n]).ok()?.is_some() {
                remote_required()?;
                if s.send_slice(DENIED).ok()? != DENIED.len() {
                    return None;
                }
                denied = true;
                s.close();
            }
        }
        if denied
            && s.send_queue() == 0
            && matches!(
                s.state(),
                tcp::State::Closed | tcp::State::TimeWait | tcp::State::FinWait2
            )
        {
            return Some(0xd1000000 | DENIED.len() as u64);
        }
        core::hint::spin_loop();
    }
    None
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(_: u64) -> u64 {
    let w = run().unwrap_or(0xdead);
    if net_device::reset() { w } else { 0xbeef }
}
