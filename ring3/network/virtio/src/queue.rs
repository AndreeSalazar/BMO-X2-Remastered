//! Split queue shadow ownership, not actual DMA. Fixed eight descriptors.
pub const DEPTH: usize = 8;
pub const BUFFER: u64 = 2048;
pub const HEADER: u32 = 12;
pub const MAX_FRAME: u32 = 1514;
pub const DESC_WRITE: u16 = 2;
pub const ARENA_BYTES: u64 = 6 * 4096 + 2 * (DEPTH as u64) * BUFFER;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Direction {
    Rx,
    Tx,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Arena,
    Length,
    Full,
    Closed,
    Index,
    Id,
    Owner,
    Epoch,
    Drain,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Descriptor {
    pub addr: u64,
    pub len: u32,
    pub flags: u16,
    pub next: u16,
}
impl Descriptor {
    pub fn encode(self) -> [u8; 16] {
        let mut b = [0; 16];
        b[..8].copy_from_slice(&self.addr.to_le_bytes());
        b[8..12].copy_from_slice(&self.len.to_le_bytes());
        b[12..14].copy_from_slice(&self.flags.to_le_bytes());
        b[14..].copy_from_slice(&self.next.to_le_bytes());
        b
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct QueueLayout {
    pub desc: u64,
    pub avail: u64,
    pub used: u64,
    pub buffers: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Arena {
    rx: QueueLayout,
    tx: QueueLayout,
}
impl Arena {
    pub fn new(start: u64, bytes: u64) -> Result<Self, Error> {
        if !start.is_multiple_of(4096)
            || start == 0
            || bytes < ARENA_BYTES
            || start.checked_add(bytes).is_none()
        {
            return Err(Error::Arena);
        }
        let queue = |page, buffers| QueueLayout {
            desc: page,
            avail: page + 4096,
            used: page + 8192,
            buffers,
        };
        Ok(Self {
            rx: queue(start, start + 24576),
            tx: queue(start + 12288, start + 24576 + DEPTH as u64 * BUFFER),
        })
    }
    pub fn layout(self, d: Direction) -> QueueLayout {
        match d {
            Direction::Rx => self.rx,
            Direction::Tx => self.tx,
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Slot {
    len: u32,
    in_flight: bool,
}
impl Slot {
    const EMPTY: Self = Self {
        len: 0,
        in_flight: false,
    };
}
pub struct Queue {
    direction: Direction,
    layout: QueueLayout,
    epoch: u64,
    open: bool,
    fault: bool,
    slots: [Slot; DEPTH],
    avail: u16,
    used: u16,
    pending: u16,
}
impl Queue {
    pub fn new(arena: Arena, direction: Direction, epoch: u64) -> Self {
        Self {
            direction,
            layout: arena.layout(direction),
            epoch,
            open: true,
            fault: false,
            slots: [Slot::EMPTY; DEPTH],
            avail: 0,
            used: 0,
            pending: 0,
        }
    }
    pub fn indices(&self) -> (u16, u16) {
        (self.avail, self.used)
    }
    pub fn in_flight(&self) -> u16 {
        self.pending
    }
    pub fn submit(&mut self, size: u32) -> Result<(u16, Descriptor), Error> {
        if !self.open || self.fault {
            return Err(Error::Closed);
        }
        let valid = match self.direction {
            Direction::Rx => size == BUFFER as u32,
            Direction::Tx => (HEADER + 14..=HEADER + MAX_FRAME).contains(&size),
        };
        if !valid {
            return Err(Error::Length);
        }
        let id = self
            .slots
            .iter()
            .position(|s| !s.in_flight)
            .ok_or(Error::Full)?;
        self.slots[id] = Slot {
            len: size,
            in_flight: true,
        };
        self.pending += 1;
        self.avail = self.avail.wrapping_add(1);
        Ok((
            id as u16,
            Descriptor {
                addr: self.layout.buffers + id as u64 * BUFFER,
                len: size,
                flags: if self.direction == Direction::Rx {
                    DESC_WRITE
                } else {
                    0
                },
                next: 0,
            },
        ))
    }
    // Each used entry is consumed in ring order. Device id may be out of
    // submission order. A valid epoch is supplied by the trusted queue owner;
    // virtio used elements do NOT carry an epoch.
    pub fn complete(&mut self, epoch: u64, observed: u16, id: u32, len: u32) -> Result<(), Error> {
        if self.fault {
            return Err(Error::Closed);
        }
        let result = self.validate(epoch, observed, id, len);
        if result.is_err() {
            self.fault = true;
            self.open = false;
            return result;
        }
        self.slots[id as usize] = Slot::EMPTY;
        self.pending -= 1;
        self.used = self.used.wrapping_add(1);
        Ok(())
    }
    fn validate(&self, epoch: u64, observed: u16, id: u32, len: u32) -> Result<(), Error> {
        if epoch != self.epoch {
            return Err(Error::Epoch);
        }
        let count = observed.wrapping_sub(self.used);
        if count == 0 || count > self.pending {
            return Err(Error::Index);
        }
        let slot = self.slots.get(id as usize).ok_or(Error::Id)?;
        if !slot.in_flight {
            return Err(Error::Owner);
        }
        match self.direction {
            Direction::Rx if len < HEADER + 14 || len > slot.len || len > HEADER + MAX_FRAME => {
                Err(Error::Length)
            }
            Direction::Tx if len != 0 => Err(Error::Length),
            _ => Ok(()),
        }
    }
    pub fn stop(&mut self) {
        self.open = false;
    }
    // A finished shadow queue is NOT evidence that physical DMA stopped.
    pub fn drained(&self) -> Result<(), Error> {
        if self.open || self.pending != 0 || self.fault {
            Err(Error::Drain)
        } else {
            Ok(())
        }
    }
}
