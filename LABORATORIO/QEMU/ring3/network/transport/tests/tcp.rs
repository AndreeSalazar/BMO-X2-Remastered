use bmo_red_http::h1;
use bmo_red_transport::{
    link::{DEPTH, MTU, Queue, QueueError},
    service::{Error, LocalServer, PAGE},
};
use bmo_redz::{self as rz, Key, MAX_IMAGE, compile, encode};
const GET: &[u8] = b"GET / HTTP/1.1\r\nHost: bmo.test:8080\r\nConnection: close\r\n\r\n";
fn origin(in_bytes: u32, out_bytes: u32) -> (LocalServer, Key) {
    let p=compile(&format!("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes {in_bytes} ms 20000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes {out_bytes} ms 20000\n")).unwrap();
    let ceiling=compile("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\nallow egress service 7 principal 42 peer 3 tcp port 8080 zone lab sessions 1 bytes 4096 ms 30000\n").unwrap();
    let key = p
        .rules()
        .find(|r| r.key.direction == rz::Direction::Ingress)
        .unwrap()
        .key;
    let mut bytes = [0; MAX_IMAGE];
    let n = encode(&p, &mut bytes).unwrap();
    (
        LocalServer::load(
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
        .unwrap(),
        key,
    )
}
#[test]
fn queue_bounded() {
    let mut q = Queue::new();
    assert_eq!(q.inject(&[0; 13]), Err(QueueError::Length));
    assert_eq!(q.inject(&[0; MTU + 1]), Err(QueueError::Length));
    for _ in 0..DEPTH {
        q.inject(&[0; 14]).unwrap();
    }
    assert!(q.is_full());
    assert_eq!(q.inject(&[0; 14]), Err(QueueError::Full));
    assert_eq!(q.stats().high_water, DEPTH);
    for _ in 0..DEPTH {
        assert!(q.discard_next());
    }
    assert!(!q.discard_next());
}
#[test]
fn stream_incremental_and_egress() {
    let (mut p, key) = origin(4096, 4096);
    p.open(0).unwrap();
    let mut out = [0x55; 512];
    for i in 0..GET.len() - 1 {
        assert_eq!(p.feed(key, &GET[i..i + 1], 1, &mut out), Ok(None));
        assert!(out.iter().all(|x| *x == 0x55));
    }
    let n = p
        .feed(key, &GET[GET.len() - 1..], 2, &mut out)
        .unwrap()
        .unwrap();
    assert_eq!(
        h1::response(&out[..n], h1::RequestContext::Ordinary, false)
            .unwrap()
            .body,
        h1::Body::Fixed(PAGE)
    );
    assert_eq!(p.feed(key, GET, 3, &mut out), Err(Error::Closed));
}
#[test]
fn egress_policy_before_publication() {
    let (mut p, key) = origin(4096, 1);
    p.open(0).unwrap();
    let mut out = [0xa5; 512];
    assert_eq!(
        p.feed(key, GET, 1, &mut out),
        Err(Error::Policy(rz::Error::Limit))
    );
    assert_eq!(out, [0xa5; 512]);
}
#[test]
fn ingress_policy_before_parser_and_buffer() {
    let (mut p, key) = origin(4, 4096);
    p.open(0).unwrap();
    let mut out = [0xa5; 512];
    assert_eq!(
        p.feed(Key { peer: 9, ..key }, b"x", 1, &mut out),
        Err(Error::Policy(rz::Error::Ticket))
    );
    assert_eq!(
        p.feed(key, b"bad HTTP!", 1, &mut out),
        Err(Error::Policy(rz::Error::Limit))
    );
    assert_eq!(out, [0xa5; 512]);
    assert_eq!(p.feed(key, b"x", 2, &mut out), Err(Error::Closed));
    p.revoke(2).unwrap();
}
#[test]
fn wrong_route_or_extra_no_response() {
    for msg in [
        b"GET /wrong HTTP/1.1\r\nHost: bmo.test:8080\r\n\r\n".as_slice(),
        b"GET / HTTP/1.1\r\nHost: bmo.test:8080\r\n\r\nextra",
    ] {
        let (mut p, k) = origin(4096, 4096);
        p.open(0).unwrap();
        let mut out = [0xa5; 512];
        assert_eq!(p.feed(k, msg, 1, &mut out), Err(Error::Route));
        assert_eq!(out, [0xa5; 512]);
    }
}

fn run(drop_packet: bool, deny: bool) -> bmo_red_transport::lab::Witness {
    let w = bmo_red_transport::lab::exchange(drop_packet, deny).expect("real TCP lab exchange");
    println!("ETH/TCP witness: {w:?}");
    w
}
#[test]
fn two_endpoints_real_tcp() {
    let w = run(false, false);
    assert!(!w.dropped && w.response_bytes > 0);
}
#[test]
fn tcp_retransmits_dropped_payload() {
    let w = run(true, false);
    assert!(w.dropped && w.response_bytes > 0);
}
#[test]
fn tcp_egress_denial_sends_no_http() {
    let w = run(false, true);
    assert_eq!(w.response_bytes, 0);
}
