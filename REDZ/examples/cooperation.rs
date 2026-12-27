//! Local synthetic Rust handler, never a network service.
use bmo_redz::*;
fn main() {
    let request = compile(include_str!("lab.redz")).unwrap();
    let ceiling=compile("redz 1\ndefault deny\nallow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 4 bytes 131072 ms 6000\nallow egress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 2 bytes 65536 ms 4000\n").unwrap();
    let mut image = [0; MAX_IMAGE];
    let n = encode(&request, &mut image).unwrap();
    let key = request
        .rules()
        .find(|r| r.key.direction == Direction::Ingress)
        .unwrap()
        .key;
    let mut bridge = RustBridge::load(&image[..n], &ceiling, 1, 0).unwrap();
    let session = bridge.open(key, 0).unwrap();
    let count = bridge
        .dispatch(&session, key, b"BMO", 0, |data| data.len())
        .unwrap();
    assert_eq!(count, 3);
    assert_eq!(
        bridge.dispatch(
            &session,
            Key { peer: 99, ..key },
            b"blocked",
            0,
            |_| panic!("must not run")
        ),
        Err(Error::Ticket)
    );
    bridge.revoke(2).unwrap();
    assert_eq!(
        bridge.dispatch(&session, key, b"blocked", 0, |_| panic!("must not run")),
        Err(Error::Epoch)
    );
    println!(
        "REDZ + Rust: accepted 3 bytes; foreign and revoked dispatch blocked. No I/O or BMO capability."
    );
}
