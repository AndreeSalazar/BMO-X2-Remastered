//! Teclas fisicas HID ya validadas por el servicio. Una transicion por flanco.
#![forbid(unsafe_code)]

pub struct Navigation {
    held: u8,
    page: u8,
    changes: u32,
}

impl Navigation {
    pub const fn new() -> Self {
        Self { held: 0, page: 0, changes: 0 }
    }

    pub fn disconnect(&mut self) {
        self.held = 0;
    }

    pub fn event(&mut self, word: u64) {
        if word >> 9 != 0x80 {
            return;
        }
        let code = word as u8;
        let bit = match code {
            0xe3 => 8,
            0xe7 => 16,
            0x59..=0x5b => 1 << (code - 0x59),
            _ => return,
        };
        if word & 256 == 0 {
            self.held &= !bit;
            return;
        }
        let previous = self.held;
        self.held |= bit;
        if bit < 8 && previous & bit == 0 && previous & 24 != 0 && self.page != code - 0x59 {
            self.page = code - 0x59;
            self.changes = self.changes.saturating_add(1);
        }
    }

    // El contador es solo diagnostico. Nunca se usa como autoridad.
    pub fn snapshot(&self) -> u64 {
        (u64::from(self.changes) << 32) | u64::from(self.page)
    }
}
