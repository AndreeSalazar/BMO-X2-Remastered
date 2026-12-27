use bmo_red_http::{
    Error, MAX_BODY, MAX_CHUNK_WIRE, MAX_CHUNKS, MAX_HEAD, MAX_START,
    h1::{self, Body, RequestContext},
};
const GET: &[u8] = b"GET /health HTTP/1.1\r\nHost: bmo.test\r\n\r\n";
const POST: &[u8] = b"POST /data HTTP/1.1\r\nHost: bmo.test\r\nContent-Length: 3\r\n\r\nabc";
const CHUNK:&[u8]=b"POST /data HTTP/1.1\r\nHost: bmo.test\r\nTransfer-Encoding: Chunked\r\n\r\n2;id=\"x\\\"y\"\r\nab\r\n1 ; tag = z\r\nc\r\n0\r\nContent-Digest: x\r\n\r\n";
#[test]
fn request_fields_and_target() {
    let m = h1::request(GET).unwrap();
    assert_eq!(m.method, b"GET");
    assert_eq!(m.target, b"/health");
    assert_eq!(m.host, b"bmo.test");
    assert_eq!(m.consumed, GET.len());
    assert_eq!(m.body, Body::Empty);
    assert_eq!(m.fields.iter().count(), 1);
    for host in [
        "127.0.0.1:8080",
        "[::1]:443",
        "example.test",
        "EXAMPLE.test.",
    ] {
        let msg = format!("GET /a%20b?x=1&y=z HTTP/1.1\r\nHost: {host}\r\n\r\n");
        assert!(h1::request(msg.as_bytes()).is_ok());
    }
    assert!(h1::request(b"OPTIONS * HTTP/1.1\r\nHost: bmo.test\r\n\r\n").is_ok());
}
#[test]
fn body_and_pipeline() {
    let mut m = POST.to_vec();
    m.extend(GET);
    let a = h1::request(&m).unwrap();
    assert_eq!(a.body, Body::Fixed(b"abc"));
    assert_eq!(a.consumed, POST.len());
    let b = h1::request(&m[a.consumed..]).unwrap();
    assert_eq!(b.consumed, GET.len());
}
#[test]
fn every_prefix_needs_more() {
    for raw in [GET, POST, CHUNK] {
        for n in 0..raw.len() {
            assert_eq!(
                h1::request(&raw[..n]),
                Err(Error::NeedMore),
                "{n} of {}",
                raw.len()
            );
        }
        assert_eq!(h1::request(raw).unwrap().consumed, raw.len());
    }
}
#[test]
fn chunk_extensions_and_trailers() {
    let a = h1::request(CHUNK).unwrap();
    let Body::Chunked(c) = a.body else { panic!() };
    assert_eq!(c.decoded_len(), 3);
    let mut b = [0xaa; 4];
    assert_eq!(c.copy_decoded(&mut b), Ok(3));
    assert_eq!(b, [b'a', b'b', b'c', 0xaa]);
    let mut small = [0xaa; 2];
    assert_eq!(c.copy_decoded(&mut small), Err(Error::Limit));
    assert_eq!(small, [0xaa; 2]);
    assert_eq!(c.trailers().iter().next().unwrap().name, b"Content-Digest");
}
#[test]
fn reject_invalid_request() {
    for raw in [
        b"GET / HTTP/1.1\r\n\r\n".as_slice(),
        b"GET / HTTP/1.1\r\nHost: a\r\nHost: a\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost : a\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a\n\n",
        b"GET / HTTP/1.1\r\nHost: a\r\n X: y\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: x@y\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: [xyz]\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a:99999\r\n\r\n",
        b"GET /%XX HTTP/1.1\r\nHost: a\r\n\r\n",
        b"GET /x#z HTTP/1.1\r\nHost: a\r\n\r\n",
        b"CONNECT a:443 HTTP/1.1\r\nHost: a\r\n\r\n",
        b"GET http://a/ HTTP/1.1\r\nHost: a\r\n\r\n",
        b"GET / HTTP/1.0\r\nHost: a\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a\r\nUpgrade: x\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a\r\nConnection: Upgrade\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a\r\nX: a\x00\r\n\r\n",
        b"GET  / HTTP/1.1\r\nHost: a\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: a\r\nConnection: content-length\r\n\r\n",
    ] {
        assert!(h1::request(raw).is_err(), "{raw:?}");
    }
}
#[test]
fn reject_ambiguous_framing() {
    for extra in [
        "Content-Length: 1\r\nContent-Length: 1",
        "Content-Length: 1, 1",
        "Content-Length: +1",
        "Content-Length: 1\r\nTransfer-Encoding: chunked",
        "Transfer-Encoding: chunked\r\nContent-Length: 1",
        "Transfer-Encoding: gzip, chunked",
        "Transfer-Encoding: chunked\r\nTransfer-Encoding: chunked",
        "Content-Length: 18446744073709551616",
        "Content-Length: 65537",
    ] {
        let msg = format!("POST / HTTP/1.1\r\nHost: a\r\n{extra}\r\n\r\n0\r\n\r\nx");
        assert!(h1::request(msg.as_bytes()).is_err(), "{extra}");
    }
}
#[test]
fn reject_bad_chunks() {
    for tail in [
        b"X\r\n".as_slice(),
        b"1;=x\r\na\r\n0\r\n\r\n",
        b"1;name=\"x\r\na\r\n0\r\n\r\n",
        b"1;name=\r\na\r\n0\r\n\r\n",
        b"1\r\naXX0\r\n\r\n",
        b"0\r\nContent-Length: 2\r\n\r\n",
        b"10001\r\n",
        b"0\r\nHost: x\r\n\r\n",
    ] {
        let mut raw = b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n".to_vec();
        raw.extend(tail);
        assert!(h1::request(&raw).is_err(), "{tail:?}");
    }
}
#[test]
fn body_and_header_limits() {
    let mut raw =
        format!("POST / HTTP/1.1\r\nHost: a\r\nContent-Length: {MAX_BODY}\r\n\r\n").into_bytes();
    raw.resize(raw.len() + MAX_BODY, b'x');
    assert_eq!(h1::request(&raw).unwrap().consumed, raw.len());
    let p = format!("GET /{} HTTP/1.1\r\nHost: a\r\n\r\n", "a".repeat(MAX_START));
    assert_eq!(h1::request(p.as_bytes()), Err(Error::Limit));
    let p = format!(
        "GET / HTTP/1.1\r\nHost: a\r\nX: {}\r\n\r\n",
        "a".repeat(MAX_HEAD)
    );
    assert_eq!(h1::request(p.as_bytes()), Err(Error::Limit));
    let p = format!("GET / HTTP/1.1\r\nHost: a\r\n{}\r\n", "X: a\r\n".repeat(64));
    assert_eq!(h1::request(p.as_bytes()), Err(Error::Limit));
}
#[test]
fn chunk_limits() {
    let h = "POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n";
    let p = format!("{h}{}0\r\n\r\n", "1\r\nx\r\n".repeat(MAX_CHUNKS + 1));
    assert_eq!(h1::request(p.as_bytes()), Err(Error::Limit));
    let chunk = format!("1;ext={}\r\nx\r\n", "a".repeat(1000));
    let p = format!(
        "{h}{}0\r\n\r\n",
        chunk.repeat(MAX_CHUNK_WIRE / chunk.len() + 1)
    );
    assert_eq!(h1::request(p.as_bytes()), Err(Error::Limit));
}
#[test]
fn response_context() {
    let h = b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\n";
    assert_eq!(
        h1::response(h, RequestContext::Head, false).unwrap().body,
        Body::Empty
    );
    assert_eq!(
        h1::response(h, RequestContext::Ordinary, false),
        Err(Error::NeedMore)
    );
    assert_eq!(
        h1::response(h, RequestContext::Ordinary, true),
        Err(Error::Truncated)
    );
    for raw in [
        b"HTTP/1.1 100 Continue\r\n\r\n".as_slice(),
        b"HTTP/1.1 204 No Content\r\n\r\n",
        b"HTTP/1.1 304 Not Modified\r\nContent-Length: 1000000\r\n\r\n",
    ] {
        assert_eq!(
            h1::response(raw, RequestContext::Ordinary, false)
                .unwrap()
                .body,
            Body::Empty
        );
    }
}
#[test]
fn response_body_framing() {
    let r = b"HTTP/1.1 200 OK\r\n\r\nabc";
    assert_eq!(
        h1::response(r, RequestContext::Ordinary, false),
        Err(Error::NeedMore)
    );
    let r = h1::response(r, RequestContext::Ordinary, true).unwrap();
    assert_eq!(r.body, Body::CloseDelimited(b"abc"));
    assert!(r.close);
    let r = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n0\r\n\r\n";
    let Body::Chunked(b) = h1::response(r, RequestContext::Ordinary, false)
        .unwrap()
        .body
    else {
        panic!()
    };
    assert_eq!(b.decoded_len(), 3);
    for raw in [
        b"HTTP/1.1 101 Switching Protocols\r\n\r\n".as_slice(),
        b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\n\r\n",
        b"HTTP/1.1 100 Continue\r\nTransfer-Encoding: chunked\r\n\r\n",
        b"HTTP/1.1 099 Bad\r\n\r\n",
        b"HTTP/1.1 600 Bad\r\n\r\n",
    ] {
        assert!(h1::response(raw, RequestContext::Ordinary, true).is_err());
    }
}
#[test]
fn serialize_and_parse_roundtrip() {
    let mut buf = [0u8; 1024];
    let n = h1::write::request(&mut buf, b"POST", b"/x", b"bmo.test", b"abc").unwrap();
    let r = h1::request(&buf[..n]).unwrap();
    assert_eq!(r.body, Body::Fixed(b"abc"));
    assert_eq!(r.consumed, n);
    assert!(r.close);
    let n = h1::write::response(&mut buf, 201, b"OK").unwrap();
    let r = h1::response(&buf[..n], RequestContext::Ordinary, false).unwrap();
    assert_eq!(r.status, 201);
    assert_eq!(r.body, Body::Fixed(b"OK"));
    assert_eq!(r.consumed, n);
}
#[test]
fn serialize_rejects_without_mutation() {
    let mut b = [42; 64];
    for (method, host) in [
        (b"CONNECT".as_slice(), b"bmo.test".as_slice()),
        (b"GET", b"x\r\nX: y"),
    ] {
        assert!(h1::write::request(&mut b, method, b"/", host, b"").is_err());
        assert_eq!(b, [42; 64]);
    }
    assert!(h1::write::response(&mut b, 200, &[b'x'; 100]).is_err());
    assert_eq!(b, [42; 64]);
    assert!(h1::write::response(&mut b, 204, b"x").is_err());
    assert_eq!(b, [42; 64]);
}
#[test]
fn deterministic_random_inputs_no_panic() {
    let mut seed = 0x13579bdfu32;
    for n in 0..4096 {
        let mut b = vec![0; n % 257];
        for x in &mut b {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            *x = seed as u8;
        }
        if let Ok(r) = h1::request(&b) {
            assert!(r.consumed <= b.len());
        }
        if let Ok(r) = h1::response(&b, RequestContext::Ordinary, true) {
            assert!(r.consumed <= b.len());
        }
    }
}
