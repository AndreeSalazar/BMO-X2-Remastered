// Ring 3 ONLY, Q35 fixture. Volatile MMIO/DMA boundary with fixed mappings.
// No external network, no direct host access. Rust shadow model is unchanged.
#![no_std]
use bmo_red_virtio::{negotiation as n, queue as q};
use core::sync::atomic::{Ordering, fence};
const COMMON: usize = 0x600000;
const DEVICE: usize = 0x602000;
const NOTIFY: usize = 0x603000;
const BASE: usize = 0x500000;
const IOVA: u64 = 0x100000;
const RX: usize = BASE + 0x6000;
const TX: usize = BASE + 0xa000;
const LIMIT: u32 = 2_000_000;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}

// All callers use fixed addresses from the Q35 guardian; no untrusted
// pointer is accepted. Queue lengths and notification offsets are checked.
fn r8(p: usize) -> u8 {
    unsafe { core::ptr::read_volatile(p as *const u8) }
}
fn r16(p: usize) -> u16 {
    unsafe { core::ptr::read_volatile(p as *const u16) }
}
fn r32(p: usize) -> u32 {
    unsafe { core::ptr::read_volatile(p as *const u32) }
}
fn w8(p: usize, v: u8) {
    unsafe { core::ptr::write_volatile(p as *mut u8, v) }
}
fn w16(p: usize, v: u16) {
    unsafe { core::ptr::write_volatile(p as *mut u16, v) }
}
fn w32(p: usize, v: u32) {
    unsafe { core::ptr::write_volatile(p as *mut u32, v) }
}
fn w64(p: usize, v: u64) {
    w32(p, v as u32);
    w32(p + 4, (v >> 32) as u32);
}
fn cpu_addr(iova: u64) -> usize {
    BASE + (iova - IOVA) as usize
}
fn reset() -> bool {
    w8(COMMON + 20, 0);
    for _ in 0..LIMIT {
        if r8(COMMON + 20) == 0 {
            return true;
        }
        core::hint::spin_loop();
    }
    false
}
fn configure(index: u16, l: q::QueueLayout) -> Option<usize> {
    w16(COMMON + 22, index);
    if r16(COMMON + 24) < 8 || r16(COMMON + 28) != 0 {
        return None;
    }
    w16(COMMON + 24, 8);
    w16(COMMON + 26, 0xffff);
    w64(COMMON + 32, l.desc);
    w64(COMMON + 40, l.avail);
    w64(COMMON + 48, l.used);
    let offset = usize::from(r16(COMMON + 30)) * 4;
    if offset + 2 > 4096 {
        return None;
    }
    w16(COMMON + 28, 1);
    if r16(COMMON + 28) != 1 || r16(COMMON + 24) != 8 {
        return None;
    }
    Some(NOTIFY + offset)
}
fn publish(l: q::QueueLayout, id: u16, d: q::Descriptor) {
    let desc = cpu_addr(l.desc) + usize::from(id) * 16;
    for (i, b) in d.encode().into_iter().enumerate() {
        w8(desc + i, b);
    }
    let avail = cpu_addr(l.avail);
    w16(avail, 1); // no interrupts: this lab polls; no MSI-X capability mapped
    w16(avail + 4, id);
    fence(Ordering::SeqCst);
    w16(avail + 2, 1);
    fence(Ordering::SeqCst);
}
fn exchange(mode: u64) -> u64 {
    let cfg = include_bytes!("../fixtures/q35.bin");
    if bmo_red_virtio::pci::Layout::parse(cfg, [0, 4096, 0, 0, 16384, 0]).is_err() {
        return 0x100;
    }
    if !reset() {
        return 0x101;
    }
    w8(COMMON + 20, 1);
    w8(COMMON + 20, 3);
    w32(COMMON, 0);
    let low = r32(COMMON + 4);
    w32(COMMON, 1);
    let high = r32(COMMON + 4);
    let offered = u64::from(low) | (u64::from(high) << 32);
    let mut neg = n::Negotiation::new();
    let Ok(features) = neg.select(offered) else {
        return 0x102;
    };
    w32(COMMON + 8, 0);
    w32(COMMON + 12, features as u32);
    w32(COMMON + 8, 1);
    w32(COMMON + 12, (features >> 32) as u32);
    w8(COMMON + 20, 11);
    if neg.features_ok(r8(COMMON + 20)).is_err() || r16(COMMON + 18) < 2 {
        return 0x103;
    }
    w16(COMMON + 16, 0xffff);
    let Ok(a) = q::Arena::new(IOVA, q::ARENA_BYTES) else {
        return 0x104;
    };
    let rl = a.layout(q::Direction::Rx);
    let tl = a.layout(q::Direction::Tx);
    let Some(rn) = configure(0, rl) else {
        return 0x105;
    };
    let Some(tn) = configure(1, tl) else {
        return 0x106;
    };
    // The separate guardian has already granted page-bounded DMA. The
    // hardware witness, not this boolean, is checked by the QMP harness.
    if neg.authorize(true, 8, 8).is_err() {
        return 0x107;
    }
    let mut mac = [0u8; 6];
    for (i, m) in mac.iter_mut().enumerate() {
        *m = r8(DEVICE + i);
    }
    if mac != [0x52, 0x54, 0, 0x12, 0x34, 0x56] {
        return 0x108;
    }
    let mut rxq = q::Queue::new(a, q::Direction::Rx, 1);
    let mut txq = q::Queue::new(a, q::Direction::Tx, 1);
    let Ok((ri, rd)) = rxq.submit(2048) else {
        return 0x109;
    };
    let Ok((ti, td)) = txq.submit(72) else {
        return 0x10a;
    };
    // Modern 12-byte virtio header + 60-byte ARP Ethernet request.
    let mut frame = [0u8; 60];
    frame[..6].fill(0xff);
    frame[6..12].copy_from_slice(&mac);
    frame[12..22].copy_from_slice(&[0x08, 0x06, 0, 1, 8, 0, 6, 4, 0, 1]);
    frame[22..28].copy_from_slice(&mac);
    frame[28..32].copy_from_slice(&[10, 0, 2, 15]);
    frame[38..42].copy_from_slice(&[10, 0, 2, 2]);
    for i in 0..12 {
        w8(TX + i, 0);
    }
    for (i, b) in frame.into_iter().enumerate() {
        w8(TX + 12 + i, b);
    }
    publish(rl, ri, rd);
    publish(tl, ti, td);
    w8(COMMON + 20, 15);
    if r8(COMMON + 20) != 15 {
        return 0x10b;
    }
    fence(Ordering::SeqCst);
    w16(rn, 0);
    w16(tn, 1);
    let ru = cpu_addr(rl.used);
    let tu = cpu_addr(tl.used);
    for _ in 0..LIMIT {
        let ri = r16(ru + 2);
        let ti = r16(tu + 2);
        if ri > 1 || ti > 1 {
            return 0x10c;
        }
        if ri == 1 && ti == 1 {
            fence(Ordering::SeqCst);
            let rlen = r32(ru + 8);
            let tlen = r32(tu + 8);
            if rxq.complete(1, ri, r32(ru + 4), rlen).is_err()
                || txq.complete(1, ti, r32(tu + 4), tlen).is_err()
            {
                return 0x10d;
            }
            if !(54..=76).contains(&rlen) {
                return 0x10e;
            }
            let start = RX + 12;
            if (0..6).any(|i| r8(start + i) != mac[i])
                || r8(start + 12) != 8
                || r8(start + 13) != 6
                || r8(start + 20) != 0
                || r8(start + 21) != 2
                || (0..4).any(|i| r8(start + 28 + i) != [10, 0, 2, 2][i])
                || (0..6).any(|i| r8(start + 32 + i) != mac[i])
                || (0..4).any(|i| r8(start + 38 + i) != [10, 0, 2, 15][i])
            {
                return 0x10f;
            }
            rxq.stop();
            txq.stop();
            if rxq.drained().is_err() || txq.drained().is_err() {
                return 0x110;
            }
            return 0xa5000000 | u64::from(rlen);
        }
        core::hint::spin_loop();
    }
    if mode == 2 && r16(ru + 2) == 0 {
        0x200
    } else {
        0x111
    }
}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode: u64) -> u64 {
    let result = exchange(mode);
    if !reset() { 0x112 } else { result }
}
