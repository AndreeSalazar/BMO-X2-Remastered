use bmo_red_http::{Error as Wire, h1, redz::Route};
use bmo_redz::{Error as Policy, Key, MAX_IMAGE, RustBridge, Zone, compile, encode};
use bmo_redz_http::{Flow, Reject};
const GET: &[u8] = b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\n";
const POST: &[u8] = b"POST /health HTTP/1.1\r\nHost: bmo.test\r\nContent-Length: 4\r\n\r\ndata";
const ROUTE: Route<'static> = Route {
    service: 7,
    method: b"GET",
    host: b"bmo.test",
    target: b"/health",
    max_body: 0,
};
fn make(quota: u32) -> (RustBridge, Key) {
    let p=compile(&format!("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes {quota} ms 10\n")).unwrap();
    let key = p.rules().next().unwrap().key;
    let mut bytes = [0; MAX_IMAGE];
    let n = encode(&p, &mut bytes).unwrap();
    (RustBridge::load(&bytes[..n], &p, 1, 0).unwrap(), key)
}
#[test]
fn every_split_and_bytewise() {
    for (message, route) in [
        (GET, ROUTE),
        (
            POST,
            Route {
                method: b"POST",
                max_body: 4,
                ..ROUTE
            },
        ),
    ] {
        for split in 1..message.len() {
            let (mut bridge, key) = make(256);
            let mut backing = [0; 128];
            let mut f = Flow::open(&mut bridge, key, route, &mut backing, 0).unwrap();
            assert_eq!(
                f.feed(&message[..split], 1, |_| panic!("early")),
                Ok(None::<()>)
            );
            assert_eq!(
                f.feed(&message[split..], 1, |r| r.consumed),
                Ok(Some(message.len()))
            );
            assert_eq!(f.metrics().head_parses, 1);
            assert_eq!(f.metrics().complete_parses, 1);
            assert_eq!(f.metrics().bytes_copied, message.len());
            assert!(f.metrics().boundary_probes <= message.len());
            assert!(f.is_closed());
        }
        let (mut bridge, key) = make(256);
        let mut backing = [0; 128];
        let mut f = Flow::open(&mut bridge, key, route, &mut backing, 0).unwrap();
        for (i, chunk) in message.chunks(1).enumerate() {
            let result = f.feed(chunk, 1, |r| r.consumed).unwrap();
            assert_eq!(
                result,
                if i + 1 == message.len() {
                    Some(message.len())
                } else {
                    None
                }
            );
        }
        assert!(f.metrics().boundary_probes <= message.len());
    }
}
#[test]
fn charge_precedes_copy_and_releases_session() {
    let (mut bridge, key) = make(5);
    let mut buf = [0; 128];
    let mut f = Flow::open(&mut bridge, key, ROUTE, &mut buf, 0).unwrap();
    assert_eq!(f.feed(b"GET ", 1, |_| ()), Ok(None));
    assert_eq!(
        f.feed(b"bad", 2, |_| panic!("not admitted")),
        Err(Reject::Policy(Policy::Limit))
    );
    assert_eq!(f.metrics().bytes_copied, 4);
    assert!(f.is_closed());
    drop(f);
    assert_eq!(bridge.active(), 0);
    assert_eq!(&buf[..4], b"\0\0\0\0");
}
#[test]
fn no_extra_or_wrong_route() {
    for raw in [
        b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\nextra".as_slice(),
        b"GET /health HTTP/1.1\r\nHost: false.test\r\n\r\n",
        b"GET /other HTTP/1.1\r\nHost: bmo.test\r\n\r\n",
    ] {
        let (mut bridge, key) = make(256);
        let mut buf = [0; 128];
        let mut f = Flow::open(&mut bridge, key, ROUTE, &mut buf, 0).unwrap();
        assert!(matches!(
            f.feed(raw, 1, |_| panic!("unauthorized")),
            Err(Reject::Route | Reject::Trailing)
        ));
        assert_eq!(f.feed(GET, 1, |_| ()), Err(Reject::Closed));
    }
}
#[test]
fn strict_framing_and_chunked_deferred() {
    for raw in [
        b"POST /health HTTP/1.1\r\nHost: bmo.test\r\nContent-Length: 4\r\nContent-Length: 4\r\n\r\n".as_slice(),
        b"POST /health HTTP/1.1\r\nHost: bmo.test\r\nTransfer-Encoding: chunked\r\nContent-Length: 1\r\n\r\n",
        b"POST /health HTTP/1.1\r\nHost: bmo.test\r\nTransfer-Encoding: chunked\r\n\r\n",
    ] {
        let (mut bridge,key)=make(256); let mut buf=[0;128];
        let mut f=Flow::open(&mut bridge,key,Route{method:b"POST",max_body:8,..ROUTE},&mut buf,0).unwrap();
        assert!(matches!(f.feed(raw,1, |_|panic!("bad framing")),Err(Reject::Wire(Wire::Framing|Wire::Unsupported))));
    }
}
#[test]
fn body_budget_and_storage() {
    let (mut bridge, key) = make(256);
    let mut buf = [0; 128];
    let mut f = Flow::open(
        &mut bridge,
        key,
        Route {
            method: b"POST",
            max_body: 3,
            ..ROUTE
        },
        &mut buf,
        0,
    )
    .unwrap();
    assert_eq!(
        f.feed(&POST[..POST.len() - 4], 1, |_| ()),
        Err(Reject::Budget)
    );
    drop(f);
    let mut small = [0; 4];
    let mut f = Flow::open(&mut bridge, key, ROUTE, &mut small, 1).unwrap();
    assert_eq!(f.feed(GET, 2, |_| ()), Err(Reject::Budget));
    assert_eq!(f.metrics().bytes_copied, 0);
}
#[test]
fn expiration_truncation_and_drop() {
    let (mut bridge, key) = make(256);
    let mut buf = [0; 128];
    {
        let mut f = Flow::open(&mut bridge, key, ROUTE, &mut buf, 0).unwrap();
        assert_eq!(f.feed(b"GET", 1, |_| ()), Ok(None));
        assert_eq!(f.eof(), Err(Reject::Wire(Wire::Truncated)));
    }
    assert_eq!(bridge.active(), 0);
    {
        let mut f = Flow::open(&mut bridge, key, ROUTE, &mut buf, 1).unwrap();
        assert_eq!(
            f.feed(GET, 11, |_| panic!("expired")),
            Err(Reject::Policy(Policy::Expired))
        );
    }
    assert_eq!(bridge.active(), 0);
    {
        let mut f = Flow::open(&mut bridge, key, ROUTE, &mut buf, 11).unwrap();
        f.feed(b"GET", 12, |_| ()).unwrap();
    }
    assert_eq!(bridge.active(), 0);
}
#[test]
fn profile_restricts_internet_and_service() {
    let (mut bridge, key) = make(256);
    let mut buf = [0; 128];
    assert!(matches!(
        Flow::open(
            &mut bridge,
            Key {
                zone: Zone::Internet,
                ..key
            },
            ROUTE,
            &mut buf,
            0
        ),
        Err(Reject::Route)
    ));
    assert!(matches!(
        Flow::open(
            &mut bridge,
            key,
            Route {
                service: 8,
                ..ROUTE
            },
            &mut buf,
            0
        ),
        Err(Reject::Route)
    ));
    assert_eq!(bridge.active(), 0);
}
#[test]
fn valid_fixed_body_once() {
    let (mut bridge, key) = make(256);
    let mut buf = [0; 128];
    let mut f = Flow::open(
        &mut bridge,
        key,
        Route {
            method: b"POST",
            max_body: 4,
            ..ROUTE
        },
        &mut buf,
        0,
    )
    .unwrap();
    assert_eq!(
        f.feed(POST, 1, |r| match r.body {
            h1::Body::Fixed(b) => b == b"data",
            _ => false,
        }),
        Ok(Some(true))
    );
    assert_eq!(f.feed(POST, 1, |_| panic!("closed")), Err(Reject::Closed));
}

#[test]
fn bounded_header_no_progress_and_clock_failure() {
    let (mut bridge, key) = make(65536);
    let mut data = vec![0u8; bmo_red_http::MAX_HEAD + 16];
    let mut buf = vec![b'a'; bmo_red_http::MAX_HEAD];
    let mut f = Flow::open(&mut bridge, key, ROUTE, &mut data, 0).unwrap();
    buf[..4].copy_from_slice(b"GET ");
    assert_eq!(
        f.feed(&buf, 1, |_| panic!("no boundary")),
        Err(Reject::Budget)
    );
    assert!(f.metrics().boundary_probes <= bmo_red_http::MAX_HEAD);
    drop(f);
    assert_eq!(bridge.active(), 0);
    let mut f = Flow::open(&mut bridge, key, ROUTE, &mut data, 1).unwrap();
    assert_eq!(f.feed(b"GET", 2, |_| ()), Ok(None));
    assert_eq!(f.feed(b"", 2, |_| ()), Err(Reject::Policy(Policy::Invalid)));
    drop(f);
    let mut f = Flow::open(&mut bridge, key, ROUTE, &mut data, 2).unwrap();
    assert_eq!(f.feed(b"G", 3, |_| ()), Ok(None));
    assert_eq!(f.feed(b"ET", 2, |_| ()), Err(Reject::Policy(Policy::Clock)));
    assert_eq!(f.metrics().bytes_copied, 1);
    drop(f);
    assert_eq!(bridge.active(), 0);
}
