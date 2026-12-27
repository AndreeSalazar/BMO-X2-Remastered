use bmo_red_virtio::{negotiation as n, pci as p, queue as q};

fn fixture() -> ([u8; 256], [u64; 6]) {
    let mut c = [0u8; 256];
    c[..4].copy_from_slice(&[0xf4, 0x1a, 0x41, 0x10]);
    c[6] = 0x10;
    c[0x34] = 0x40;
    c[0x20] = 0x0c; // 64-bit memory BAR4, high half BAR5.
    for (at, next, len, ty, offset, span) in [
        (0x40, 0x54, 16, 1, 0u32, 56u32),
        (0x54, 0x68, 20, 2, 0x3000, 0x1000),
        (0x68, 0x78, 16, 3, 0x1000, 1),
        (0x78, 0, 16, 4, 0x2000, 6),
    ] {
        c[at..at + 5].copy_from_slice(&[9, next, len, ty, 4]);
        c[at + 8..at + 12].copy_from_slice(&offset.to_le_bytes());
        c[at + 12..at + 16].copy_from_slice(&span.to_le_bytes());
    }
    c[0x64..0x68].copy_from_slice(&4u32.to_le_bytes());
    (c, [0, 0, 0, 0, 16384, 0])
}
#[test]
fn pci_layout() {
    let (c, b) = fixture();
    let l = p::Layout::parse(&c, b).unwrap();
    assert_eq!(l.common.length, 56);
    assert_eq!(l.notification(1), Ok(0x3004));
    assert_eq!(l.notification(1023), Ok(0x3ffc));
    assert_eq!(l.notification(1024), Err(p::Error::Notify));
}
#[test]
fn pci_bad_identity() {
    let (mut c, b) = fixture();
    c[0] = 0;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Identity));
}
#[test]
fn pci_loop() {
    let (mut c, b) = fixture();
    c[0x79] = 0x40;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Chain));
}
#[test]
fn pci_unaligned() {
    let (mut c, b) = fixture();
    c[0x41] = 0x55;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Chain));
}
#[test]
fn pci_inside_cap() {
    let (mut c, b) = fixture();
    c[0x41] = 0x48;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Chain));
}
#[test]
fn pci_missing() {
    let (mut c, b) = fixture();
    c[0x69] = 0;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Missing));
}
#[test]
fn pci_duplicate() {
    let (mut c, b) = fixture();
    c[0x7b] = 1;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Duplicate));
}
#[test]
fn pci_mmio_oob() {
    let (mut c, b) = fixture();
    c[0x5c..0x60].copy_from_slice(&u32::MAX.to_le_bytes());
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Bounds));
}
#[test]
fn pci_overlap() {
    let (mut c, b) = fixture();
    c[0x70..0x74].fill(0);
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Overlap));
}
#[test]
fn pci_high_half() {
    let (mut c, mut b) = fixture();
    c[0x44] = 5;
    b[5] = 16384;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Bar));
}
#[test]
fn pci_short_notify() {
    let (mut c, b) = fixture();
    c[0x56] = 16;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Capability));
}
#[test]
fn pci_notify_multiplier() {
    let (mut c, b) = fixture();
    c[0x64] = 6;
    assert_eq!(p::Layout::parse(&c, b), Err(p::Error::Notify));
}
#[test]
fn pci_mutations_never_panic() {
    let (c, b) = fixture();
    for byte in 0..256 {
        for bit in 0..8 {
            let mut m = c;
            m[byte] ^= 1 << bit;
            let _ = p::Layout::parse(&m, b);
        }
    }
    let mut seed = 0x13579bdfu32;
    for _ in 0..4096 {
        let mut m = c;
        for _ in 0..16 {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            m[(seed & 255) as usize] = (seed >> 8) as u8;
        }
        let _ = p::Layout::parse(&m, b);
    }
}
#[test]
fn negotiation_strict() {
    let mut s = n::Negotiation::new();
    assert_eq!(s.select(u64::MAX), Ok(n::REQUIRED));
    assert_eq!(s.features_ok(0x0b), Ok(()));
    assert_eq!(s.authorize(true, 8, 8), Ok(()));
    assert_eq!(s.phase(), n::Phase::Ready);
}
#[test]
fn negotiation_no_iommu() {
    let mut s = n::Negotiation::new();
    assert_eq!(s.select(n::VERSION_1 | n::MAC), Err(n::Error::Required));
    assert_eq!(s.phase(), n::Phase::Failed);
}
#[test]
fn negotiation_reject() {
    let mut s = n::Negotiation::new();
    s.select(n::REQUIRED).unwrap();
    assert_eq!(s.features_ok(3), Err(n::Error::DeviceRejected));
}
#[test]
fn negotiation_domain() {
    let mut s = n::Negotiation::new();
    s.select(n::REQUIRED).unwrap();
    s.features_ok(11).unwrap();
    assert_eq!(s.authorize(false, 8, 8), Err(n::Error::NoGrant));
}
#[test]
fn negotiation_queue() {
    let mut s = n::Negotiation::new();
    s.select(n::REQUIRED).unwrap();
    s.features_ok(11).unwrap();
    assert_eq!(s.authorize(true, 7, 8), Err(n::Error::Queue));
}
fn arena() -> q::Arena {
    q::Arena::new(0x100000, q::ARENA_BYTES).unwrap()
}
#[test]
fn arena_bounds_and_direction() {
    assert_eq!(
        q::Arena::new(0x100001, q::ARENA_BYTES),
        Err(q::Error::Arena)
    );
    assert_eq!(
        q::Arena::new(0x100000, q::ARENA_BYTES - 1),
        Err(q::Error::Arena)
    );
    assert_eq!(
        q::Arena::new(u64::MAX - 4095, q::ARENA_BYTES),
        Err(q::Error::Arena)
    );
    let a = arena();
    let r = a.layout(q::Direction::Rx);
    let t = a.layout(q::Direction::Tx);
    assert_eq!(r.avail - r.desc, 4096);
    assert_eq!(r.used - r.avail, 4096);
    assert_eq!(t.desc - r.desc, 12288);
    assert_eq!(t.buffers - r.buffers, 16384);
    assert!(t.buffers + 16384 <= 0x100000 + q::ARENA_BYTES);
}
#[test]
fn queue_full_draining() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    for i in 0..8 {
        let (id, d) = r.submit(2048).unwrap();
        assert_eq!(id, i);
        assert_eq!(d.flags, 2);
        assert_eq!(d.next, 0);
    }
    assert_eq!(r.submit(2048), Err(q::Error::Full));
    r.stop();
    assert_eq!(r.submit(2048), Err(q::Error::Closed));
    assert_eq!(r.drained(), Err(q::Error::Drain));
    for i in (0..8).rev() {
        r.complete(1, 8, i, 100).unwrap();
    }
    assert_eq!(r.drained(), Ok(()));
}
#[test]
fn queue_tx_zero_used() {
    let mut t = q::Queue::new(arena(), q::Direction::Tx, 2);
    let (id, d) = t.submit(1526).unwrap();
    assert_eq!(d.flags, 0);
    assert_eq!(d.encode()[8..12], 1526u32.to_le_bytes());
    t.complete(2, 1, id.into(), 0).unwrap();
}
#[test]
fn queue_tx_nonzero_used() {
    let mut t = q::Queue::new(arena(), q::Direction::Tx, 2);
    t.submit(60).unwrap();
    assert_eq!(t.complete(2, 1, 0, 1), Err(q::Error::Length));
    assert_eq!(t.submit(60), Err(q::Error::Closed));
}
#[test]
fn queue_invalid_id() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    r.submit(2048).unwrap();
    assert_eq!(r.complete(1, 1, 8, 100), Err(q::Error::Id));
}
#[test]
fn queue_duplicate() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    r.submit(2048).unwrap();
    r.submit(2048).unwrap();
    r.complete(1, 2, 0, 100).unwrap();
    assert_eq!(r.complete(1, 2, 0, 100), Err(q::Error::Owner));
}
#[test]
fn queue_oversize() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    r.submit(2048).unwrap();
    assert_eq!(r.complete(1, 1, 0, 1527), Err(q::Error::Length));
}
#[test]
fn queue_invalid_index() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    r.submit(2048).unwrap();
    assert_eq!(r.complete(1, 2, 0, 100), Err(q::Error::Index));
}
#[test]
fn queue_epoch() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    r.submit(2048).unwrap();
    assert_eq!(r.complete(2, 1, 0, 100), Err(q::Error::Epoch));
}
#[test]
fn queue_wrap() {
    let mut r = q::Queue::new(arena(), q::Direction::Rx, 1);
    for i in 1..=65537u32 {
        let (id, _) = r.submit(2048).unwrap();
        r.complete(1, i as u16, id.into(), 100).unwrap();
    }
    assert_eq!(r.indices(), (1, 1));
}

#[test]
fn actual_q35_pci_snapshot() {
    let c = include_bytes!("../fixtures/q35.bin");
    let l = p::Layout::parse(c, [0, 4096, 0, 0, 16384, 0]).unwrap();
    assert_eq!(
        l.common,
        p::Region {
            bar: 4,
            offset: 0,
            length: 4096
        }
    );
    assert_eq!(l.isr.offset, 0x1000);
    assert_eq!(l.device.offset, 0x2000);
    assert_eq!(l.notification(1), Ok(0x3004));
}
