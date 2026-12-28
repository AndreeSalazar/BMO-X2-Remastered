//! Synthetic isolated two-link TCP experiment (HOST/QEMU), not live NIC.
use crate::{
    link::{DEPTH, End, Queue},
    service::{Error, LocalServer, PAGE},
};
use bmo_red_http::h1;
use bmo_redz::{self as rz, Key, MAX_IMAGE, compile, encode};
use smoltcp::{
    iface::{Config, Interface, SocketSet},
    socket::tcp,
    time::Instant,
    wire::{EthernetAddress, IpAddress, IpCidr},
};
const GET: &[u8] = b"GET / HTTP/1.1\r\nHost: bmo.test:8080\r\nConnection: close\r\n\r\n";
const ALLOW: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\n";
const DENY: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 1 ms 20000\n";
const CEILING: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\n";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Witness {
    pub fragments: u16,
    pub arp: u16,
    pub tcp: u16,
    pub dropped: bool,
    pub response_bytes: u16,
}
fn iface(device: &mut End<'_>, id: u8) -> Option<Interface> {
    let mut cfg = Config::new(EthernetAddress([2, 0, 0, 0, 0, id]).into());
    cfg.random_seed = u64::from(id) * 0x13579bdf;
    let mut iface = Interface::new(cfg, device, Instant::from_millis(0));
    let mut ok = false;
    iface.update_ip_addrs(|ips| {
        ok = ips
            .push(IpCidr::new(IpAddress::v4(192, 0, 2, id), 24))
            .is_ok();
    });
    ok.then_some(iface)
}
fn origin(deny_egress: bool) -> Option<(LocalServer, Key)> {
    let p = compile(if deny_egress { DENY } else { ALLOW }).ok()?;
    let ceiling = compile(CEILING).ok()?;
    let key = p
        .rules()
        .find(|r| r.key.direction == rz::Direction::Ingress)?
        .key;
    let mut bytes = [0; MAX_IMAGE];
    let n = encode(&p, &mut bytes).ok()?;
    let app = LocalServer::load(
        &bytes[..n],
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
    Some((app, key))
}
/// All frames stay within the two fixed queues. No system time or sockets.
pub fn exchange(drop_packet: bool, deny_egress: bool) -> Option<Witness> {
    let mut c2s = Queue::new();
    let mut s2c = Queue::new();
    let mut ci = iface(&mut End::new(&mut s2c, &mut c2s), 1)?;
    let mut si = iface(&mut End::new(&mut c2s, &mut s2c), 2)?;
    let (mut crx, mut ctx, mut srx, mut stx) = ([0u8; 1024], [0u8; 1024], [0u8; 1024], [0u8; 1024]);
    let mut cs = [Default::default()];
    let mut ss = [Default::default()];
    let mut client = SocketSet::new(&mut cs[..]);
    let mut server = SocketSet::new(&mut ss[..]);
    let ch = client.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut crx[..]),
        tcp::SocketBuffer::new(&mut ctx[..]),
    ));
    let sh = server.add(tcp::Socket::new(
        tcp::SocketBuffer::new(&mut srx[..]),
        tcp::SocketBuffer::new(&mut stx[..]),
    ));
    server.get_mut::<tcp::Socket>(sh).listen(8080).ok()?;
    client
        .get_mut::<tcp::Socket>(ch)
        .connect(ci.context(), (IpAddress::v4(192, 0, 2, 2), 8080), 49152)
        .ok()?;
    let (mut app, key) = origin(deny_egress)?;
    let mut opened = false;
    let (mut sent, mut recv_len) = (0usize, 0usize);
    let mut received = [0u8; 512];
    let mut out = [0u8; 512];
    let (mut dropped, mut response_sent, mut denied, mut close_observed) =
        (false, false, false, false);
    let mut calls = 0u16;
    for tick in 0..2500i64 {
        let now = Instant::from_millis(tick * 10);
        ci.poll(now, &mut End::new(&mut s2c, &mut c2s), &mut client);
        if drop_packet && !dropped && sent > 0 && c2s.discard_next_tcp_payload() {
            dropped = true;
        }
        si.poll(now, &mut End::new(&mut c2s, &mut s2c), &mut server);
        {
            let socket = client.get_mut::<tcp::Socket>(ch);
            if socket.can_send() && sent < GET.len() {
                let end = (sent + 11).min(GET.len());
                sent += socket.send_slice(&GET[sent..end]).ok()?;
            }
            if socket.can_recv() {
                let mut b = [0; 32];
                let n = socket.recv_slice(&mut b).ok()?;
                let end = recv_len.checked_add(n)?;
                received.get_mut(recv_len..end)?.copy_from_slice(&b[..n]);
                recv_len = end;
            }
            if sent == GET.len() && !socket.may_recv() {
                close_observed = true;
                socket.close();
            }
        }
        {
            let socket = server.get_mut::<tcp::Socket>(sh);
            if socket.can_recv() {
                let ep = socket.remote_endpoint()?;
                if ep.addr != IpAddress::v4(192, 0, 2, 1) || ep.port != 49152 {
                    return None;
                }
                if !opened {
                    app.open((tick * 10) as u64).ok()?;
                    opened = true;
                }
                let mut frag = [0; 13];
                let n = socket.recv_slice(&mut frag).ok()?;
                calls = calls.checked_add(1)?;
                match app.feed(key, &frag[..n], (tick * 10) as u64, &mut out) {
                    Ok(None) => {}
                    Ok(Some(n)) => {
                        if socket.send_slice(&out[..n]).ok()? != n {
                            return None;
                        }
                        response_sent = true;
                        socket.close();
                    }
                    Err(Error::Policy(rz::Error::Limit)) if deny_egress => {
                        denied = true;
                        socket.close();
                    }
                    Err(_) => return None,
                }
            }
        }
        if deny_egress && denied && close_observed {
            break;
        }
        if response_sent
            && close_observed
            && h1::response(&received[..recv_len], h1::RequestContext::Ordinary, true).is_ok()
        {
            break;
        }
    }
    if !opened || sent != GET.len() || !close_observed || drop_packet != dropped {
        return None;
    }
    if deny_egress {
        if !denied || response_sent || recv_len != 0 {
            return None;
        }
    } else {
        if !response_sent {
            return None;
        }
        let r = h1::response(&received[..recv_len], h1::RequestContext::Ordinary, true).ok()?;
        if r.status != 200 || r.body != h1::Body::Fixed(PAGE) || r.consumed != recv_len {
            return None;
        }
    }
    let a = c2s.stats();
    let z = s2c.stats();
    if a.arp == 0
        || z.arp == 0
        || a.tcp == 0
        || z.tcp == 0
        || calls < 2
        || a.high_water > DEPTH
        || z.high_water > DEPTH
    {
        return None;
    }
    Some(Witness {
        fragments: calls,
        arp: u16::try_from(a.arp + z.arp).ok()?,
        tcp: u16::try_from(a.tcp + z.tcp).ok()?,
        dropped,
        response_bytes: u16::try_from(recv_len).ok()?,
    })
}
