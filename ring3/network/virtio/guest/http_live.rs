// Q35 loopback HTTP service, real NIC -> smoltcp -> Rust + REDZ.
#![no_std]
mod net_device;
use bmo_red_transport::service::{Error, LocalServer};
use bmo_redz::{self as rz, Key, MAX_IMAGE, compile, encode};
use net_device::Nic;
use smoltcp::{
    iface::{Config, Interface, SocketSet},
    socket::tcp,
    time::Instant,
    wire::{EthernetAddress, IpAddress, IpCidr},
};
const ALLOW: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\n";
const DENY: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 1 ms 20000\n";
const CEILING: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\n";
#[unsafe(no_mangle)]
static mut NET_READY: u64 = 0;
#[unsafe(no_mangle)]
static mut NET_COUNTS: u64 = 0;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
// QEMU TCG timestamp approximation, NOT calibrated physical time. Host
// independently bounds the VM lifetime. Never use this for actual policy TTL.
fn cycles() -> u64 {
    unsafe { core::arch::x86_64::_rdtsc() }
}
fn serve(mode: u64) -> Option<u64> {
    let deny = mode == 3;
    if mode != 1 && mode != 4 && !deny {
        return None;
    }
    let p = compile(if deny { DENY } else { ALLOW }).ok()?;
    let ceiling = compile(CEILING).ok()?;
    let key = p
        .rules()
        .find(|r| r.key.direction == rz::Direction::Ingress)?
        .key;
    let mut image = [0; MAX_IMAGE];
    let n = encode(&p, &mut image).ok()?;
    let mut app = LocalServer::load(
        &image[..n],
        &ceiling,
        key,
        Key {
            direction: rz::Direction::Egress,
            ..key
        },
        1,
        0,
    )
    .ok()?;
    let mut nic = Nic::open()?;
    let mut c = Config::new(EthernetAddress(nic.mac()).into());
    c.random_seed = 0x13579bdf;
    let start = cycles();
    let mut iface = Interface::new(c, &mut nic, Instant::from_millis(0));
    let mut ok = false;
    iface.update_ip_addrs(|ips| {
        ok = ips
            .push(IpCidr::new(IpAddress::v4(10, 0, 2, 15), 24))
            .is_ok();
    });
    if !ok {
        return None;
    }
    // There is deliberately no default route to Internet.
    let (mut rx, mut tx) = ([0u8; 4096], [0u8; 2048]);
    let mut ss = [Default::default()];
    let mut sockets = SocketSet::new(&mut ss[..]);
    let sh = sockets.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut rx[..]),
        tcp::SocketBuffer::new(&mut tx[..]),
    ));
    sockets.get_mut::<tcp::Socket>(sh).listen(8080).ok()?;
    unsafe {
        core::ptr::write_volatile(&raw mut NET_READY, 0x5245445a);
    }
    let mut opened = false;
    let mut sent = None;
    let mut denied = false;
    let mut invalid = false;
    let mut out = [0u8; 512];
    let mut fragments = 0u16;
    // Approximate elapsed millis for lab only; actual monotonic clock is a future BMO contract.
    for _ in 0..100_000_000u32 {
        let ms = cycles().wrapping_sub(start) / 1_000_000;
        if ms > 30000 || !nic.healthy() {
            return None;
        }
        iface.poll(Instant::from_millis(ms as i64), &mut nic, &mut sockets);
        let socket = sockets.get_mut::<tcp::Socket>(sh);
        if socket.can_recv() && sent.is_none() && !denied && !invalid {
            let ep = socket.remote_endpoint()?;
            // Only the fixed slirp endpoint in this fixture; IP is not auth.
            if ep.addr != IpAddress::v4(10, 0, 2, 2) {
                return None;
            }
            if !opened {
                app.open(ms).ok()?;
                opened = true;
            }
            let mut frag = [0; 128];
            let count = socket.recv_slice(&mut frag).ok()?;
            if count == 0 {
                continue;
            }
            fragments = fragments.checked_add(1)?;
            match app.feed(key, &frag[..count], ms, &mut out) {
                Ok(None) => {}
                Ok(Some(n)) if !deny => {
                    if socket.send_slice(&out[..n]).ok()? != n {
                        return None;
                    }
                    sent = Some(n);
                    socket.close();
                }
                Err(Error::Policy(rz::Error::Limit)) if deny => {
                    denied = true;
                    socket.close();
                }
                Err(Error::Route | Error::Wire(_) | Error::Limit) => {
                    invalid = true;
                    socket.close();
                }
                _ => return None,
            }
        }
        if (sent.is_some() || denied || invalid)
            && socket.send_queue() == 0
            && matches!(socket.state(), tcp::State::Closed | tcp::State::TimeWait)
        {
            unsafe {
                core::ptr::write_volatile(
                    &raw mut NET_COUNTS,
                    (u64::from(nic.rx_frames) << 32)
                        | (u64::from(nic.tx_frames) << 16)
                        | u64::from(fragments),
                );
            }
            return Some(if invalid {
                0xb3000000
            } else if deny {
                0xb2000000
            } else {
                0xb1000000 | sent? as u64
            });
        }
        core::hint::spin_loop();
    }
    None
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    let w = serve(mode).unwrap_or(0xdead);
    if net_device::reset() { w } else { 0xbeef }
}
