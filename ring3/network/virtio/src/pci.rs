//! Read-only PCI snapshot parser, restricted modern VirtIO-net profile.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Identity,
    Chain,
    Capability,
    Duplicate,
    Missing,
    Bar,
    Bounds,
    Overlap,
    Notify,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Region {
    pub bar: u8,
    pub offset: u32,
    pub length: u32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Layout {
    pub common: Region,
    pub notify: Region,
    pub isr: Region,
    pub device: Region,
    pub multiplier: u32,
}
fn u32_at(x: &[u8], at: usize) -> u32 {
    u32::from_le_bytes([x[at], x[at + 1], x[at + 2], x[at + 3]])
}
impl Layout {
    // BAR sizes are separately trusted inventory, not from capability bytes.
    // Zero = absent, I/O, high half, or ungranted. No config-space writes.
    pub fn parse(cfg: &[u8; 256], sizes: [u64; 6]) -> Result<Self, Error> {
        if cfg[..4] != [0xf4, 0x1a, 0x41, 0x10] || cfg[14] & 0x7f != 0 || cfg[6] & 0x10 == 0 {
            return Err(Error::Identity);
        }
        let mut seen = [false; 64];
        let mut occupied = [false; 256];
        let mut caps = [None; 4];
        let mut multiplier = 0;
        let mut at = usize::from(cfg[0x34]);
        while at != 0 {
            if !(0x40..=0xfc).contains(&at)
                || at % 4 != 0
                || seen[at / 4]
                || occupied[at]
                || occupied[at + 1]
            {
                return Err(Error::Chain);
            }
            seen[at / 4] = true;
            occupied[at] = true;
            occupied[at + 1] = true;
            let next = usize::from(cfg[at + 1]);
            if cfg[at] == 0x11 {
                if at + 12 > 256 {
                    return Err(Error::Capability);
                }
                for pos in &mut occupied[at + 2..at + 12] {
                    if *pos {
                        return Err(Error::Overlap);
                    }
                    *pos = true;
                }
            }
            if cfg[at] == 9 {
                let len = usize::from(cfg[at + 2]);
                if len < 16 || at + len > 256 {
                    return Err(Error::Capability);
                }
                for pos in &mut occupied[at + 2..at + len] {
                    if *pos {
                        return Err(Error::Overlap);
                    }
                    *pos = true;
                }
                let ty = cfg[at + 3];
                if (1..=4).contains(&ty) {
                    let slot = usize::from(ty - 1);
                    if caps[slot].is_some() {
                        return Err(Error::Duplicate);
                    }
                    let bar = usize::from(cfg[at + 4]);
                    if bar >= 6 || sizes[bar] == 0 {
                        return Err(Error::Bar);
                    }
                    // PCI memory BAR low word (not I/O, not reserved type,
                    // not upper half of a preceding 64 bit BAR).
                    let mut idx = 0;
                    while idx < bar {
                        let raw = u32_at(cfg, 0x10 + 4 * idx);
                        idx += if raw & 7 == 4 { 2 } else { 1 };
                    }
                    let raw = u32_at(cfg, 0x10 + 4 * bar);
                    if idx != bar || (raw & 7 != 0 && raw & 7 != 4) || (raw & 7 == 4 && bar == 5) {
                        return Err(Error::Bar);
                    }
                    let offset = u32_at(cfg, at + 8);
                    let length = u32_at(cfg, at + 12);
                    let min = [56, 2, 1, 6][slot];
                    if length < min
                        || u64::from(offset) + u64::from(length) > sizes[bar]
                        || (ty == 1 && !offset.is_multiple_of(4))
                        || (ty == 2 && !offset.is_multiple_of(2))
                    {
                        return Err(Error::Bounds);
                    }
                    if ty == 2 {
                        if len < 20 {
                            return Err(Error::Capability);
                        }
                        multiplier = u32_at(cfg, at + 16);
                        if multiplier != 0 && (multiplier < 4 || !multiplier.is_power_of_two()) {
                            return Err(Error::Notify);
                        }
                    }
                    let r = Region {
                        bar: bar as u8,
                        offset,
                        length,
                    };
                    for old in caps.iter().flatten() {
                        let old: &Region = old;
                        if r.bar == old.bar
                            && u64::from(r.offset) < u64::from(old.offset) + u64::from(old.length)
                            && u64::from(old.offset) < u64::from(r.offset) + u64::from(r.length)
                        {
                            return Err(Error::Overlap);
                        }
                    }
                    caps[slot] = Some(r);
                }
            }
            at = next;
        }
        Ok(Self {
            common: caps[0].ok_or(Error::Missing)?,
            notify: caps[1].ok_or(Error::Missing)?,
            isr: caps[2].ok_or(Error::Missing)?,
            device: caps[3].ok_or(Error::Missing)?,
            multiplier,
        })
    }
    // No NOTIFICATION_DATA negotiated: 16-bit notification.
    pub fn notification(&self, queue_offset: u16) -> Result<u64, Error> {
        let rel = u64::from(queue_offset) * u64::from(self.multiplier);
        if rel + 2 > u64::from(self.notify.length) {
            return Err(Error::Notify);
        }
        Ok(u64::from(self.notify.offset) + rel)
    }
}
