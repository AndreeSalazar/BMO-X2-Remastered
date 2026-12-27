// Q35 lab CONNECT tunnel. Outbound endpoint is fixed guestfwd route, not
// unbounded network access. TLS is negotiated by the client and origin.
#![no_std]
mod net_device;
use bmo_red_tunnel::{Connect, OK, Tunnel};
use bmo_redz::Direction;
use net_device::Nic;
use smoltcp::{
    iface::{Config, Interface, SocketHandle, SocketSet},
    socket::tcp,
    time::Instant,
    wire::{EthernetAddress, IpAddress, IpCidr},
};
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
fn cycles() -> u64 {
    unsafe { core::arch::x86_64::_rdtsc() }
}
fn relay(
    sockets: &mut SocketSet,
    source: SocketHandle,
    dest: SocketHandle,
    t: &mut Tunnel,
    d: Direction,
    now: u64,
) -> Option<()> {
    let capacity = {
        let s = sockets.get::<tcp::Socket>(dest);
        if !s.can_send() {
            return Some(());
        }
        s.send_capacity().checked_sub(s.send_queue())?
    };
    let mut buf = [0u8; 1024];
    let cap = capacity.min(buf.len());
    if cap == 0 {
        return Some(());
    }
    let count = {
        let s = sockets.get_mut::<tcp::Socket>(source);
        if !s.can_recv() {
            return Some(());
        }
        s.recv_slice(&mut buf[..cap]).ok()?
    };
    if count == 0 {
        return Some(());
    }
    t.charge(d, &buf[..count], now).ok()?;
    if sockets
        .get_mut::<tcp::Socket>(dest)
        .send_slice(&buf[..count])
        .ok()?
        != count
    {
        return None;
    }
    Some(())
}
fn terminal(s: &tcp::Socket) -> bool {
    matches!(s.state(), tcp::State::Closed | tcp::State::TimeWait)
}
fn serve(mode: u64) -> Option<u64> {
    let mut nic = Nic::open()?;
    let mut c = Config::new(EthernetAddress(nic.mac()).into());
    c.random_seed = 0x2468ace;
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
    let (mut ar, mut aw, mut br, mut bw) = ([0u8; 4096], [0u8; 4096], [0u8; 4096], [0u8; 4096]);
    let mut storage = [Default::default(), Default::default()];
    let mut sockets = SocketSet::new(&mut storage[..]);
    let a = sockets.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut ar[..]),
        tcp::SocketBuffer::new(&mut aw[..]),
    ));
    let z = sockets.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut br[..]),
        tcp::SocketBuffer::new(&mut bw[..]),
    ));
    sockets.get_mut::<tcp::Socket>(a).listen(8080).ok()?;
    unsafe {
        core::ptr::write_volatile(&raw mut NET_READY, 0x5245445a);
    }
    let mut connect = Connect::new();
    let mut tunnel = None;
    let mut established = false;
    let mut rejected = false;
    let mut ending = false;
    let mut end_at = 0u64;
    for _ in 0..200_000_000u32 {
        let now = cycles().wrapping_sub(start) / 1_000_000;
        if now > 55000 || !nic.healthy() {
            return None;
        }
        iface.poll(Instant::from_millis(now as i64), &mut nic, &mut sockets);
        if tunnel.is_none() && !rejected {
            let s = sockets.get_mut::<tcp::Socket>(a);
            if s.can_recv() {
                if s.remote_endpoint()?.addr != IpAddress::v4(10, 0, 2, 2) {
                    return None;
                }
                let mut head = [0; 256];
                let n = s.recv_slice(&mut head).ok()?;
                if n == 0 {
                    continue;
                }
                match connect.feed(&head[..n]) {
                    Ok(None) => {}
                    Ok(Some(permit)) => match Tunnel::open(permit, mode == 3, now) {
                        Ok(t) => {
                            tunnel = Some(t);
                            sockets
                                .get_mut::<tcp::Socket>(z)
                                .connect(
                                    iface.context(),
                                    (IpAddress::v4(10, 0, 2, 100), 443),
                                    49152,
                                )
                                .ok()?;
                        }
                        Err(_) => {
                            rejected = true;
                            s.close();
                        }
                    },
                    Err(_) => {
                        rejected = true;
                        s.close();
                    }
                }
            }
        }
        if rejected && terminal(sockets.get::<tcp::Socket>(a)) {
            return Some(0xb5000000);
        }
        if tunnel.is_some()
            && !established
            && sockets.get::<tcp::Socket>(z).state() == tcp::State::Established
        {
            if sockets.get_mut::<tcp::Socket>(a).send_slice(OK).ok()? != OK.len() {
                return None;
            }
            established = true;
        }
        if let Some(t) = tunnel.as_mut().filter(|_| established) {
            if relay(&mut sockets, a, z, t, Direction::Egress, now).is_none()
                || relay(&mut sockets, z, a, t, Direction::Ingress, now).is_none()
            {
                return None;
            }
            if !ending
                && ((!sockets.get::<tcp::Socket>(a).may_recv()
                    && !sockets.get::<tcp::Socket>(a).can_recv())
                    || (!sockets.get::<tcp::Socket>(z).may_recv()
                        && !sockets.get::<tcp::Socket>(z).can_recv()))
            {
                sockets.get_mut::<tcp::Socket>(a).close();
                sockets.get_mut::<tcp::Socket>(z).close();
                ending = true;
                end_at = now;
            }
            if ending
                && sockets.get::<tcp::Socket>(a).send_queue() == 0
                && sockets.get::<tcp::Socket>(z).send_queue() == 0
                && ((terminal(sockets.get::<tcp::Socket>(a))
                    && terminal(sockets.get::<tcp::Socket>(z)))
                    || now.saturating_sub(end_at) > 1000)
            {
                unsafe {
                    core::ptr::write_volatile(
                        &raw mut NET_COUNTS,
                        (u64::from(t.inbound) << 32) | u64::from(t.outbound),
                    );
                }
                t.close();
                return Some(0xb4000000);
            }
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
