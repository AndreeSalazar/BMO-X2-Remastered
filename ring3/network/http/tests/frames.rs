use bmo_red_http::{Error, h2, h3};
fn f2(kind: u8, flags: u8, stream: u32, p: &[u8]) -> Vec<u8> {
    let n = p.len() as u32;
    let mut b = vec![(n >> 16) as u8, (n >> 8) as u8, n as u8, kind, flags];
    b.extend(stream.to_be_bytes());
    b.extend(p);
    b
}
fn check2(kind: u8, flags: u8, stream: u32, p: &[u8]) -> Result<(), Error> {
    let b = f2(kind, flags, stream, p);
    h2::validate_known(h2::frame(&b, h2::DEFAULT_MAX)?)
}
#[test]
fn http2_boundary_and_prefix() {
    let mut b = f2(0, 1, 0x80000001, b"abc");
    let n = b.len();
    b.extend(f2(4, 0, 0, b""));
    for at in 0..n {
        assert_eq!(h2::frame(&b[..at], h2::DEFAULT_MAX), Err(Error::NeedMore));
    }
    let f = h2::frame(&b, h2::DEFAULT_MAX).unwrap();
    assert_eq!(f.stream, 1);
    assert_eq!(f.payload, b"abc");
    assert_eq!(f.consumed, n);
    assert_eq!(h2::validate_known(f), Ok(()));
    assert_eq!(h2::frame(&b, 100), Err(Error::Limit));
}
#[test]
fn http2_size_and_padding() {
    let b = f2(0, 0, 1, &vec![0; h2::DEFAULT_MAX + 1]);
    assert_eq!(h2::frame(&b, h2::DEFAULT_MAX), Err(Error::Limit));
    assert_eq!(check2(0, 0, 0, b"x"), Err(Error::Framing));
    assert_eq!(check2(0, 8, 1, &[1, b'a', 0]), Ok(()));
    assert_eq!(check2(0, 8, 1, &[2, b'a']), Err(Error::Framing));
    assert_eq!(check2(1, 0x20, 1, &[0, 0, 0, 1, 0]), Err(Error::Framing));
    assert_eq!(check2(1, 0x20, 1, &[0, 0, 0, 2, 0]), Ok(()));
}
#[test]
fn http2_control_frames() {
    assert_eq!(check2(2, 0, 1, &[0, 0, 0, 2, 0]), Ok(()));
    assert_eq!(check2(3, 0, 1, &[0; 4]), Ok(()));
    assert_eq!(check2(3, 0, 0, &[0; 4]), Err(Error::Framing));
    assert_eq!(check2(4, 1, 0, b""), Ok(()));
    assert_eq!(check2(4, 1, 0, &[0; 6]), Err(Error::Framing));
    assert_eq!(check2(4, 0, 1, b""), Err(Error::Framing));
    assert_eq!(check2(4, 0, 0, &[0, 2, 0, 0, 0, 2]), Err(Error::Framing));
    assert_eq!(check2(4, 0, 0, &[0, 5, 0, 0, 0x40, 0]), Ok(()));
    assert_eq!(check2(4, 0, 0, &[0, 5, 0, 0, 0, 1]), Err(Error::Framing));
    assert_eq!(check2(6, 0, 0, &[0; 8]), Ok(()));
    assert_eq!(check2(6, 0, 1, &[0; 8]), Err(Error::Framing));
    assert_eq!(check2(7, 0, 0, &[0; 7]), Err(Error::Framing));
    assert_eq!(check2(8, 0, 0, &[0; 4]), Err(Error::Framing));
    assert_eq!(check2(8, 0, 0, &[0, 0, 0, 1]), Ok(()));
    assert_eq!(check2(9, 0, 0, b""), Err(Error::Framing));
    assert_eq!(check2(0xfa, 0xff, 0, b"x"), Ok(()));
}
#[test]
fn quic_varint_widths() {
    for (b, n) in [
        (vec![63], 63),
        (vec![0x40, 64], 64),
        (vec![0x80, 0, 0x40, 0], 16384),
        (vec![0xff; 8], (1u64 << 62) - 1),
        (vec![0x40, 0], 0),
    ] {
        assert_eq!(h3::varint(&b), Ok((n, b.len())));
        for i in 0..b.len() {
            assert_eq!(h3::varint(&b[..i]), Err(Error::NeedMore));
        }
    }
}
#[test]
fn h3_frame_boundary() {
    let b = b"\x00\x03abc\x04\x00";
    for i in 0..5 {
        assert_eq!(h3::frame(&b[..i], 64), Err(Error::NeedMore));
    }
    let f = h3::frame(b, 64).unwrap();
    assert_eq!(f.payload, b"abc");
    assert_eq!(f.consumed, 5);
    assert_eq!(h3::frame(b, 2), Err(Error::Limit));
    assert_eq!(h3::frame(&b[5..], 64).unwrap().kind, 4);
}
#[test]
fn h3_settings_and_control() {
    let mut c = h3::Control::default();
    let data = h3::frame(b"\x00\x00", 64).unwrap();
    assert_eq!(c.receive(data), Err(Error::Framing));
    let s = h3::frame(b"\x04\x06\x01\x20\x06\x10\x07\x02", 64).unwrap();
    let got = c.receive(s).unwrap().unwrap();
    assert_eq!(got.qpack_capacity, Some(32));
    assert_eq!(got.field_section_size, Some(16));
    assert_eq!(got.blocked_streams, Some(2));
    assert_eq!(c.receive(s), Err(Error::Framing));
    assert_eq!(c.receive(data), Err(Error::Framing));
    assert_eq!(c.receive(h3::frame(b"\x07\x01\x00", 64).unwrap()), Ok(None));
    for raw in [
        b"\x01\x00\x01\x01".as_slice(),
        b"\x02\x00",
        b"\x01",
        b"\x08\x02",
    ] {
        assert_eq!(h3::settings(raw), Err(Error::Framing));
    }
}
#[test]
fn frame_fuzz() {
    let mut seed = 0x76189u32;
    for n in 0..4096 {
        let mut b = vec![0; n % 257];
        for x in &mut b {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            *x = seed as u8;
        }
        if let Ok(f) = h2::frame(&b, h2::DEFAULT_MAX) {
            assert!(f.consumed <= b.len());
            let _ = h2::validate_known(f);
        }
        if let Ok(f) = h3::frame(&b, 256) {
            assert!(f.consumed <= b.len());
        }
        let _ = h3::settings(&b);
    }
}
