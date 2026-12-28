use bmo_red_tunnel::{Connect, Error, Tunnel};
use bmo_redz::{Direction, Error as R};
const GOOD:&[u8]=b"CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: www.youtube.com:443\r\nProxy-Connection: keep-alive\r\nUser-Agent: test\r\n\r\n";
#[test]
fn split_every_byte() {
    let mut p = Connect::new();
    for i in 0..GOOD.len() {
        assert_eq!(
            p.feed(&GOOD[i..i + 1]).unwrap().is_some(),
            i + 1 == GOOD.len()
        );
    }
    assert_eq!(p.feed(b"x"), Err(Error::Closed));
}
#[test]
fn rejects_targets() {
    for s in [
        "www.youtube.com:80",
        "www.youtube.com.evil:443",
        "127.0.0.1:443",
        "www.youtube.com:443@evil",
        "youtube.com:443",
        "www.youtube.com:0443",
    ] {
        let a = format!("CONNECT {s} HTTP/1.1\r\nHost: {s}\r\n\r\n");
        assert_eq!(Connect::new().feed(a.as_bytes()), Err(Error::Target));
    }
}
#[test]
fn rejects_duplicate_host() {
    let a=b"CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: www.youtube.com:443\r\nHost: www.youtube.com:443\r\n\r\n";
    assert_eq!(Connect::new().feed(a), Err(Error::Header));
}
#[test]
fn rejects_body() {
    let mut a = GOOD.to_vec();
    a.extend_from_slice(b"fake TLS");
    assert_eq!(Connect::new().feed(&a), Err(Error::Malformed));
}
#[test]
fn rejects_transfer_and_length() {
    for h in [
        "Transfer-Encoding: chunked",
        "Content-Length: 0",
        "Proxy-Authorization: Basic x",
        "Upgrade: websocket",
        " Host: www.youtube.com:443",
    ] {
        let a = format!(
            "CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: www.youtube.com:443\r\n{h}\r\n\r\n"
        );
        assert_eq!(Connect::new().feed(a.as_bytes()), Err(Error::Header));
    }
}
#[test]
fn bounded() {
    assert_eq!(Connect::new().feed(&[0; 4097]), Err(Error::TooLarge));
}
#[test]
fn denies_egress_before_open() {
    assert!(matches!(
        Tunnel::open(Connect::new().feed(GOOD).unwrap().unwrap(), true, 0),
        Err(Error::Policy(R::Denied))
    ));
}
#[test]
fn quotas() {
    let mut t = Tunnel::open(Connect::new().feed(GOOD).unwrap().unwrap(), false, 1).unwrap();
    let bytes = [1u8; 4096];
    for _ in 0..64 {
        t.charge(Direction::Egress, &bytes, 2).unwrap();
    }
    assert_eq!(t.outbound, 262144);
    assert_eq!(
        t.charge(Direction::Egress, b"x", 2),
        Err(Error::Policy(R::Limit))
    );
    assert_eq!(t.charge(Direction::Ingress, b"x", 3), Err(Error::Closed));
}
#[test]
fn elapsed() {
    let mut t = Tunnel::open(Connect::new().feed(GOOD).unwrap().unwrap(), false, 5).unwrap();
    assert_eq!(
        t.charge(Direction::Ingress, b"x", 60005),
        Err(Error::Policy(R::Expired))
    );
    assert_eq!(t.charge(Direction::Egress, b"x", 60006), Err(Error::Closed));
}
#[test]
fn mutations() {
    for i in 0..GOOD.len() {
        for b in 0..8 {
            let mut v = GOOD.to_vec();
            v[i] ^= 1 << b;
            let _ = Connect::new().feed(&v);
        }
    }
}

#[test]
fn bare_lf_never_accepted() {
    let b = b"CONNECT www.youtube.com:443 HTTP/1.1\r\n\nHost: www.youtube.com:443\r\n\r\n";
    assert_eq!(Connect::new().feed(b), Err(Error::Malformed));
}
