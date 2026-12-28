//! Bounded Ethernet memory link. No OS socket, NIC, raw IO or DMA.
use smoltcp::phy::{Device, DeviceCapabilities, Medium, RxToken, TxToken};
use smoltcp::time::Instant;

pub const MTU: usize = 1514;
pub const DEPTH: usize = 4;
#[derive(Clone, Copy)]
struct Frame {
    len: u16,
    bytes: [u8; MTU],
}
impl Frame {
    const EMPTY: Self = Self {
        len: 0,
        bytes: [0; MTU],
    };
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum QueueError {
    Full,
    Length,
}
#[derive(Default, Clone, Copy, Debug)]
pub struct Stats {
    pub frames: u64,
    pub octets: u64,
    pub arp: u64,
    pub ipv4: u64,
    pub tcp: u64,
    pub high_water: usize,
    pub rejected: u64,
}
pub struct Queue {
    slots: [Frame; DEPTH],
    head: usize,
    len: usize,
    stats: Stats,
}
impl Default for Queue {
    fn default() -> Self {
        Self::new()
    }
}
impl Queue {
    pub fn new() -> Self {
        Self {
            slots: [Frame::EMPTY; DEPTH],
            head: 0,
            len: 0,
            stats: Stats::default(),
        }
    }
    pub fn len(&self) -> usize {
        self.len
    }
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }
    pub fn is_full(&self) -> bool {
        self.len == DEPTH
    }
    pub fn stats(&self) -> Stats {
        self.stats
    }
    fn push(&mut self, frame: Frame) -> Result<(), QueueError> {
        let n = usize::from(frame.len);
        if !(14..=MTU).contains(&n) {
            self.stats.rejected = self.stats.rejected.saturating_add(1);
            return Err(QueueError::Length);
        }
        if self.is_full() {
            self.stats.rejected = self.stats.rejected.saturating_add(1);
            return Err(QueueError::Full);
        }
        let at = (self.head + self.len) % DEPTH;
        self.slots[at] = frame;
        self.len += 1;
        self.stats.frames = self.stats.frames.saturating_add(1);
        self.stats.octets = self.stats.octets.saturating_add(n as u64);
        self.stats.high_water = self.stats.high_water.max(self.len);
        match [frame.bytes[12], frame.bytes[13]] {
            [8, 6] => self.stats.arp = self.stats.arp.saturating_add(1),
            [8, 0] => {
                self.stats.ipv4 = self.stats.ipv4.saturating_add(1);
                if n >= 34 && frame.bytes[23] == 6 {
                    self.stats.tcp = self.stats.tcp.saturating_add(1);
                }
            }
            _ => {}
        };
        Ok(())
    }
    pub fn inject(&mut self, bytes: &[u8]) -> Result<(), QueueError> {
        if !(14..=MTU).contains(&bytes.len()) {
            self.stats.rejected = self.stats.rejected.saturating_add(1);
            return Err(QueueError::Length);
        }
        let mut frame = Frame::EMPTY;
        frame.len = bytes.len() as u16;
        frame.bytes[..bytes.len()].copy_from_slice(bytes);
        self.push(frame)
    }
    fn pop(&mut self) -> Option<Frame> {
        if self.len == 0 {
            return None;
        }
        let old = core::mem::replace(&mut self.slots[self.head], Frame::EMPTY);
        self.head = (self.head + 1) % DEPTH;
        self.len -= 1;
        Some(old)
    }
    /// Lab only: discard a queued IPv4 TCP frame carrying payload to check
    /// retransmission. Does not generate or modify network packets.
    pub fn discard_next_tcp_payload(&mut self) -> bool {
        if self.is_empty() {
            return false;
        }
        let f = &self.slots[self.head];
        let n = usize::from(f.len);
        let b = &f.bytes[..n];
        if b.len() < 54 || b[12..14] != [8, 0] || b[14] >> 4 != 4 || b[23] != 6 {
            return false;
        }
        let ip = usize::from(b[14] & 15) * 4;
        if ip < 20 || 14 + ip + 20 > n {
            return false;
        }
        let tcp = 14 + ip;
        let h = usize::from(b[tcp + 12] >> 4) * 4;
        let total = usize::from(u16::from_be_bytes([b[16], b[17]]));
        if h < 20 || 14 + total > n || ip + h >= total {
            return false;
        }
        self.pop().is_some()
    }
    pub fn discard_next(&mut self) -> bool {
        self.pop().is_some()
    }
}
pub struct End<'a> {
    rx: &'a mut Queue,
    tx: &'a mut Queue,
}
impl<'a> End<'a> {
    pub fn new(rx: &'a mut Queue, tx: &'a mut Queue) -> Self {
        Self { rx, tx }
    }
}
pub struct Rx(Frame);
pub struct Tx<'a>(&'a mut Queue);
impl RxToken for Rx {
    fn consume<R, F: FnOnce(&[u8]) -> R>(self, f: F) -> R {
        f(&self.0.bytes[..usize::from(self.0.len)])
    }
}
impl TxToken for Tx<'_> {
    fn consume<R, F: FnOnce(&mut [u8]) -> R>(self, len: usize, f: F) -> R {
        // Device contract: stack must never ask for more than reported MTU.
        // Exclusive mutable queue borrow keeps the previously reserved slot free.
        assert!(
            (14..=MTU).contains(&len),
            "smoltcp Tx length outside device MTU"
        );
        let mut packet = Frame::EMPTY;
        packet.len = len as u16;
        let r = f(&mut packet.bytes[..len]);
        assert!(
            self.0.push(packet).is_ok(),
            "exclusive transmit reservation"
        );
        r
    }
}
impl Device for End<'_> {
    type RxToken<'a>
        = Rx
    where
        Self: 'a;
    type TxToken<'a>
        = Tx<'a>
    where
        Self: 'a;
    fn receive(&mut self, _: Instant) -> Option<(Rx, Tx<'_>)> {
        if self.tx.is_full() {
            return None;
        }
        self.rx.pop().map(|f| (Rx(f), Tx(self.tx)))
    }
    fn transmit(&mut self, _: Instant) -> Option<Tx<'_>> {
        if self.tx.is_full() {
            None
        } else {
            Some(Tx(self.tx))
        }
    }
    fn capabilities(&self) -> DeviceCapabilities {
        let mut caps = DeviceCapabilities::default();
        caps.medium = Medium::Ethernet;
        caps.max_transmission_unit = MTU;
        caps.max_burst_size = Some(1);
        caps
    }
}
