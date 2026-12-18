//! Estado persistente del escritorio. Ningun acceso a USB ni a direcciones.
#![forbid(unsafe_code)]

#[derive(Default)]
pub struct Spaces {
    held: u16,
    pub page: u8,
    pub panel: u8,
}

impl Spaces {
    pub fn release(&mut self) {
        self.held = 0;
    }

    pub fn input(&mut self, word: u64) -> bool {
        if word >> 9 != 0x80 {
            return false;
        }
        let code = word as u8;
        let id = match code {
            0x59..=0x61 => code - 0x59,
            0xe3 => 9,
            0xe7 => 10,
            0x3b | 0x3c => code - 0x3b + 11,
            0x29 => 13,
            _ => return false,
        };
        let bit = 1u16 << id;
        if word & 256 == 0 {
            self.held &= !bit;
            return false;
        }
        let old = self.held;
        self.held |= bit;
        if old & bit != 0 {
            return false;
        }
        let prior = (self.page, self.panel);
        match id {
            0..=8 if old & 0x600 != 0 => {
                self.page = id;
                self.panel = 0;
            }
            11 | 12 => {
                let panel = id - 10;
                self.panel = if panel == self.panel { 0 } else { panel };
            }
            13 => self.panel = 0,
            _ => {}
        }
        prior != (self.page, self.panel)
    }
}
