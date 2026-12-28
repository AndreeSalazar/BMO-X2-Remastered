use bmo_red_http::{
    Error, h1,
    redz::{HttpIngress, Reject, Route},
};
use bmo_redz::{self as rz, Key, MAX_IMAGE, Policy, compile, encode};
const GET: &[u8] = b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\n";
const ROUTE: Route<'_> = Route {
    service: 7,
    method: b"GET",
    host: b"bmo.test",
    target: b"/health",
    max_body: 0,
};
fn fixture(bytes: u32) -> (Vec<u8>, Policy, Key) {
    let p=compile(&format!("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes {bytes} ms 10\n")).unwrap();
    let ceiling=compile("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 2 bytes 200 ms 20\n").unwrap();
    let key = p.rules().next().unwrap().key;
    let mut img = [0; MAX_IMAGE];
    let n = encode(&p, &mut img).unwrap();
    (img[..n].to_vec(), ceiling, key)
}
#[test]
fn rust_http_after_redz() {
    let (image, ceiling, k) = fixture(200);
    let mut b = HttpIngress::load(&image, &ceiling, 1, 0, ROUTE).unwrap();
    let s = b.open(k, 0).unwrap();
    let n = b
        .receive(&s, k, GET, 1, |request| {
            assert_eq!(request.target, b"/health");
            let mut out = [0; 128];
            let n = h1::write::response(&mut out, 200, b"OK").unwrap();
            assert_eq!(
                h1::response(&out[..n], h1::RequestContext::Ordinary, false)
                    .unwrap()
                    .body,
                h1::Body::Fixed(b"OK")
            );
            n
        })
        .unwrap();
    assert!(n > 2);
}
#[test]
fn redz_denies_before_parser() {
    let (img, ceiling, k) = fixture(2);
    let mut b = HttpIngress::load(&img, &ceiling, 1, 0, ROUTE).unwrap();
    let s = b.open(k, 0).unwrap();
    assert_eq!(
        b.receive(&s, k, b"nonsense", 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Limit))
    );
    assert_eq!(
        b.receive(&s, Key { peer: 9, ..k }, b"x", 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Ticket))
    );
    b.revoke(2).unwrap();
    assert_eq!(
        b.receive(&s, k, b"x", 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Epoch))
    );
}
#[test]
fn request_requires_exact_route_and_single_message() {
    let (img, ceiling, k) = fixture(200);
    for raw in [
        b"GET /other HTTP/1.1\r\nHost: bmo.test\r\n\r\n".as_slice(),
        b"GET /health HTTP/1.1\r\nHost: other.test\r\n\r\n",
        b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\nextra",
    ] {
        let mut b = HttpIngress::load(&img, &ceiling, 1, 0, ROUTE).unwrap();
        let s = b.open(k, 0).unwrap();
        assert!(matches!(
            b.receive(&s, k, raw, 0, |_| panic!("called")),
            Err(Reject::Route | Reject::Bundle)
        ));
        assert_eq!(
            b.receive(&s, k, GET, 0, |_| panic!("called")),
            Err(Reject::Policy(rz::Error::Ticket))
        );
    }
}
#[test]
fn framing_failure_terminal() {
    let (img, ceiling, k) = fixture(200);
    let mut b = HttpIngress::load(&img, &ceiling, 1, 0, ROUTE).unwrap();
    let s = b.open(k, 0).unwrap();
    assert_eq!(
        b.receive(&s, k, b"G", 0, |_| panic!("called")),
        Err(Reject::Wire(Error::NeedMore))
    );
    assert_eq!(
        b.receive(&s, k, GET, 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Ticket))
    );
}
#[test]
fn ceiling_no_authority() {
    let (img, _, _) = fixture(200);
    assert!(matches!(
        HttpIngress::load(&img, &Policy::deny_all(), 1, 0, ROUTE),
        Err(Reject::Policy(rz::Error::Denied))
    ));
}

#[test]
fn route_is_bound_to_local_service() {
    let (img, ceiling, k) = fixture(200);
    assert!(matches!(
        HttpIngress::load(
            &img,
            &ceiling,
            1,
            0,
            Route {
                service: 0,
                ..ROUTE
            }
        ),
        Err(Reject::Route)
    ));
    let mut b = HttpIngress::load(
        &img,
        &ceiling,
        1,
        0,
        Route {
            service: 8,
            ..ROUTE
        },
    )
    .unwrap();
    assert!(matches!(b.open(k, 0), Err(Reject::Route)));
}

#[test]
fn route_body_quota_and_connection_close() {
    let (img, ceiling, k) = fixture(200);
    let mut b = HttpIngress::load(&img, &ceiling, 1, 0, ROUTE).unwrap();
    let s = b.open(k, 0).unwrap();
    assert_eq!(
        b.receive(
            &s,
            k,
            b"GET /health HTTP/1.1\r\nHost: bmo.test\r\nContent-Length: 1\r\n\r\nx",
            0,
            |_| panic!("called")
        ),
        Err(Reject::Route)
    );
    assert_eq!(
        b.receive(&s, k, GET, 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Ticket))
    );
    let s = b.open(k, 0).unwrap();
    assert_eq!(
        b.receive(
            &s,
            k,
            b"GET /health HTTP/1.1\r\nHost: bmo.test\r\nConnection: close\r\n\r\n",
            0,
            |_| 42
        ),
        Ok(42)
    );
    assert_eq!(
        b.receive(&s, k, GET, 0, |_| panic!("called")),
        Err(Reject::Policy(rz::Error::Ticket))
    );
}
