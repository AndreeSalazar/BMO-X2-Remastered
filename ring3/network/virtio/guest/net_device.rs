// Q35-only Device adapter. Volatile operations stay in this Ring 3 fixture.
use bmo_red_virtio::{negotiation as n, pci, queue as q};
use core::sync::atomic::{Ordering, fence};
use smoltcp::phy::{Device, DeviceCapabilities, Medium, RxToken, TxToken};
use smoltcp::time::Instant;

const COMMON: usize = 0x600000;
const DEVICE: usize = 0x602000;
const NOTIFY: usize = 0x603000;
const BASE: usize = 0x500000;
const IOVA: u64 = 0x100000;
const MAX: usize = 1514;
const WAIT: u32 = 2_000_000;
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
pub fn reset() -> bool {
    w8(COMMON + 20, 0);
    for _ in 0..WAIT {
        if r8(COMMON + 20) == 0 {
            return true;
        }
        core::hint::spin_loop();
    }
    false
}
fn configure(index: u16, l: q::QueueLayout, layout: &pci::Layout) -> Option<usize> {
    w16(COMMON + 22, index);
    if r16(COMMON + 24) < 8 || r16(COMMON + 28) != 0 {
        return None;
    }
    w16(COMMON + 24, 8);
    w16(COMMON + 26, 0xffff);
    w64(COMMON + 32, l.desc);
    w64(COMMON + 40, l.avail);
    w64(COMMON + 48, l.used);
    let offset = layout.notification(r16(COMMON + 30)).ok()?;
    if !(0x3000..0x3fff).contains(&offset) {
        return None;
    }
    w16(COMMON + 28, 1);
    if r16(COMMON + 28) != 1 || r16(COMMON + 24) != 8 {
        return None;
    }
    Some(NOTIFY + (offset as usize - 0x3000))
}
fn publish(l: q::QueueLayout, id: u16, d: q::Descriptor, index: u16) {
    let desc = cpu_addr(l.desc) + usize::from(id) * 16;
    for (i, b) in d.encode().into_iter().enumerate() {
        w8(desc + i, b);
    }
    let avail = cpu_addr(l.avail);
    w16(avail, 1);
    w16(avail + 4 + usize::from(index.wrapping_sub(1) % 8) * 2, id);
    fence(Ordering::SeqCst);
    w16(avail + 2, index);
    fence(Ordering::SeqCst);
}
pub struct Nic {
    rx: q::Queue,
    tx: q::Queue,
    rl: q::QueueLayout,
    tl: q::QueueLayout,
    rn: usize,
    tn: usize,
    failed: bool,
    mac: [u8; 6],
    pub rx_frames: u16,
    pub tx_frames: u16,
}
impl Nic {
    pub fn open() -> Option<Self> {
        let layout = pci::Layout::parse(
            include_bytes!("../fixtures/q35.bin"),
            [0, 4096, 0, 0, 16384, 0],
        )
        .ok()?;
        if !reset() {
            return None;
        }
        w8(COMMON + 20, 1);
        w8(COMMON + 20, 3);
        w32(COMMON, 0);
        let low = r32(COMMON + 4);
        w32(COMMON, 1);
        let high = r32(COMMON + 4);
        let mut neg = n::Negotiation::new();
        let f = neg.select(u64::from(low) | (u64::from(high) << 32)).ok()?;
        w32(COMMON + 8, 0);
        w32(COMMON + 12, f as u32);
        w32(COMMON + 8, 1);
        w32(COMMON + 12, (f >> 32) as u32);
        w8(COMMON + 20, 11);
        neg.features_ok(r8(COMMON + 20)).ok()?;
        if r16(COMMON + 18) < 2 {
            return None;
        }
        w16(COMMON + 16, 0xffff);
        let a = q::Arena::new(IOVA, q::ARENA_BYTES).ok()?;
        let rl = a.layout(q::Direction::Rx);
        let tl = a.layout(q::Direction::Tx);
        let rn = configure(0, rl, &layout)?;
        let tn = configure(1, tl, &layout)?;
        neg.authorize(true, 8, 8).ok()?;
        let mut mac = [0; 6];
        for (i, m) in mac.iter_mut().enumerate() {
            *m = r8(DEVICE + i);
        }
        if mac != [0x52, 0x54, 0, 0x12, 0x34, 0x56] {
            return None;
        }
        let mut nic = Self {
            rx: q::Queue::new(a, q::Direction::Rx, 1),
            tx: q::Queue::new(a, q::Direction::Tx, 1),
            rl,
            tl,
            rn,
            tn,
            failed: false,
            mac,
            rx_frames: 0,
            tx_frames: 0,
        };
        nic.post_rx()?;
        w8(COMMON + 20, 15);
        if r8(COMMON + 20) != 15 {
            return None;
        }
        fence(Ordering::SeqCst);
        w16(rn, 0);
        Some(nic)
    }
    pub fn mac(&self) -> [u8; 6] {
        self.mac
    }
    pub fn healthy(&self) -> bool {
        !self.failed && r8(COMMON + 20) == 15
    }
    fn post_rx(&mut self) -> Option<()> {
        let (id, d) = self.rx.submit(2048).ok()?;
        publish(self.rl, id, d, self.rx.indices().0);
        Some(())
    }
    fn recv_frame(&mut self) -> Option<Packet> {
        if !self.healthy() {
            self.failed = true;
            return None;
        }
        let used = cpu_addr(self.rl.used);
        let seen = r16(used + 2);
        let previous = self.rx.indices().1;
        if seen == previous {
            return None;
        }
        if seen.wrapping_sub(previous) != 1 {
            self.failed = true;
            return None;
        }
        fence(Ordering::SeqCst);
        let entry = used + 4 + usize::from(previous % 8) * 8;
        let id = r32(entry);
        let len = r32(entry + 4);
        if self.rx.complete(1, seen, id, len).is_err() {
            self.failed = true;
            return None;
        }
        let mut pkt = Packet {
            bytes: [0; MAX],
            len: (len - 12) as usize,
        };
        let addr = cpu_addr(self.rl.buffers) + id as usize * 2048;
        // Only the minimal feature set was negotiated. Reject unexpected header.
        if r8(addr) != 0 || r8(addr + 1) != 0 {
            self.failed = true;
            return None;
        }
        for (i, x) in pkt.bytes[..pkt.len].iter_mut().enumerate() {
            *x = r8(addr + 12 + i);
        }
        self.rx_frames = self.rx_frames.saturating_add(1);
        if self.post_rx().is_none() {
            self.failed = true;
            return None;
        }
        w16(self.rn, 0);
        Some(pkt)
    }
    fn send_frame(&mut self, data: &[u8]) -> Option<()> {
        if !self.healthy() || !(14..=MAX).contains(&data.len()) {
            return None;
        }
        let padded = data.len().max(60);
        let (id, d) = self.tx.submit((12 + padded) as u32).ok()?;
        let addr = cpu_addr(d.addr);
        for i in 0..12 {
            w8(addr + i, 0);
        }
        for (i, v) in data.iter().enumerate() {
            w8(addr + 12 + i, *v);
        }
        for i in data.len()..padded {
            w8(addr + 12 + i, 0);
        }
        publish(self.tl, id, d, self.tx.indices().0);
        w16(self.tn, 1);
        let used = cpu_addr(self.tl.used);
        let prev = self.tx.indices().1;
        for _ in 0..WAIT {
            let seen = r16(used + 2);
            if seen != prev {
                if seen.wrapping_sub(prev) != 1 {
                    return None;
                }
                fence(Ordering::SeqCst);
                let entry = used + 4 + usize::from(prev % 8) * 8;
                self.tx.complete(1, seen, r32(entry), r32(entry + 4)).ok()?;
                self.tx_frames = self.tx_frames.saturating_add(1);
                return Some(());
            }
            core::hint::spin_loop();
        }
        None
    }
}
pub struct Packet {
    bytes: [u8; MAX],
    len: usize,
}
pub struct Tx<'a>(&'a mut Nic);
impl RxToken for Packet {
    fn consume<R, F: FnOnce(&[u8]) -> R>(self, f: F) -> R {
        f(&self.bytes[..self.len])
    }
}
impl TxToken for Tx<'_> {
    fn consume<R, F: FnOnce(&mut [u8]) -> R>(self, len: usize, f: F) -> R {
        // smoltcp respects the reported MTU. A violation fails closed.
        assert!((14..=MAX).contains(&len));
        let mut data = [0; MAX];
        let ret = f(&mut data[..len]);
        if self.0.send_frame(&data[..len]).is_none() {
            self.0.failed = true;
        }
        ret
    }
}
impl Device for Nic {
    type RxToken<'a>
        = Packet
    where
        Self: 'a;
    type TxToken<'a>
        = Tx<'a>
    where
        Self: 'a;
    fn receive(&mut self, _: Instant) -> Option<(Packet, Tx<'_>)> {
        let pkt = self.recv_frame()?;
        Some((pkt, Tx(self)))
    }
    fn transmit(&mut self, _: Instant) -> Option<Tx<'_>> {
        self.healthy().then_some(Tx(self))
    }
    fn capabilities(&self) -> DeviceCapabilities {
        let mut cap = DeviceCapabilities::default();
        cap.medium = Medium::Ethernet;
        cap.max_transmission_unit = MAX;
        cap.max_burst_size = Some(1);
        cap
    }
}
