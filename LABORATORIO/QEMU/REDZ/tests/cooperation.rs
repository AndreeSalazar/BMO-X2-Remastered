use bmo_redz::*;
use core::cell::Cell;
const SRC: &str = "redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes 4 ms 10\n";
fn fixture() -> (Vec<u8>, Policy, Key) {
    let p = compile(SRC).unwrap();
    let ceiling=compile("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 2 bytes 8 ms 20\n").unwrap();
    let k = p.rules().next().unwrap().key;
    let mut b = [0; MAX_IMAGE];
    let n = encode(&p, &mut b).unwrap();
    (b[..n].to_vec(), ceiling, k)
}
#[test]
fn call_only_after_quota() {
    let (image, ceiling, k) = fixture();
    let mut b = RustBridge::load(&image, &ceiling, 1, 0).unwrap();
    let s = b.open(k, 0).unwrap();
    let count = Cell::new(0);
    assert_eq!(
        b.dispatch(&s, k, b"ab", 0, |p| {
            count.set(count.get() + 1);
            p.len()
        }),
        Ok(2)
    );
    assert_eq!(
        b.dispatch(&s, k, b"xyz", 0, |_| count.set(99)),
        Err(Error::Limit)
    );
    assert_eq!(
        b.dispatch(&s, k, b"cd", 0, |p| {
            count.set(count.get() + 1);
            p.len()
        }),
        Ok(2)
    );
    assert_eq!(
        b.dispatch(&s, k, b"e", 0, |_| count.set(99)),
        Err(Error::Limit)
    );
    assert_eq!(count.get(), 2);
}
#[test]
fn identity_and_time_do_not_execute() {
    let (image, ceiling, k) = fixture();
    let mut b = RustBridge::load(&image, &ceiling, 1, 0).unwrap();
    let s = b.open(k, 0).unwrap();
    for foreign in [
        Key { peer: 4, ..k },
        Key { principal: 43, ..k },
        Key { service: 8, ..k },
        Key {
            zone: Zone::Internet,
            ..k
        },
    ] {
        assert_eq!(
            b.dispatch(&s, foreign, b"x", 0, |_| panic!("foreign dispatch")),
            Err(Error::Ticket)
        );
    }
    assert_eq!(
        b.dispatch(&s, k, b"x", 10, |_| panic!("expired dispatch")),
        Err(Error::Expired)
    );
    assert_eq!(b.active(), 0);
}
#[test]
fn no_capability_from_image() {
    let (image, ceiling, k) = fixture();
    assert!(matches!(
        RustBridge::load(&image, &Policy::deny_all(), 1, 0),
        Err(Error::Denied)
    ));
    let mut invalid = image.clone();
    invalid[4] = 2;
    assert!(matches!(
        RustBridge::load(&invalid, &ceiling, 1, 0),
        Err(Error::Version)
    ));
    let mut b = RustBridge::load(&image, &ceiling, 1, 0).unwrap();
    let s = b.open(k, 0).unwrap();
    b.revoke(2).unwrap();
    assert_eq!(b.active(), 0);
    assert_eq!(
        b.dispatch(&s, k, b"x", 0, |_| panic!("stale")),
        Err(Error::Epoch)
    );
    assert_eq!(
        b.activate(&image, &Policy::deny_all(), 3, 0),
        Err(Error::Denied)
    );
    b.activate(&image, &ceiling, 3, 0).unwrap();
    let new = b.open(k, 0).unwrap();
    assert_eq!(
        b.dispatch(&s, k, b"x", 0, |_| panic!("stale")),
        Err(Error::Epoch)
    );
    assert_eq!(b.dispatch(&new, k, b"x", 0, |p| p[0]), Ok(b'x'));
}
#[test]
fn handler_error_is_charged() {
    let (image, ceiling, k) = fixture();
    let mut b = RustBridge::load(&image, &ceiling, 1, 0).unwrap();
    let s = b.open(k, 0).unwrap();
    assert_eq!(
        b.dispatch(&s, k, b"abcd", 0, |_| Err::<(), u8>(7)),
        Ok(Err(7))
    );
    assert_eq!(
        b.dispatch(&s, k, b"a", 0, |_| panic!("refunded")),
        Err(Error::Limit)
    );
    b.close(&s, k, 0).unwrap();
    assert_eq!(
        b.dispatch(&s, k, b"x", 0, |_| panic!("closed")),
        Err(Error::Ticket)
    );
}
