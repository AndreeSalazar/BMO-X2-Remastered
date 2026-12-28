//! Event state and panel geometry, independent of drawing.
#![forbid(unsafe_code)]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Desk {
    pub page: u8,
    pub panel: u8,
    pub style: u8,
    pub x: i16,
    pub y: i16,
}
// Shared panel geometry for input and rendering.
pub fn panel_bounds(panel: u8) -> (i32, i32, i32, i32) {
    if panel == 2 {
        (430, 57, 350, 257)
    } else {
        (146, 108, 508, 344)
    }
}

impl Desk {
    pub const fn new() -> Self {
        Self {
            page: 0,
            panel: 0,
            style: 0,
            x: 400,
            y: 300,
        }
    }
    #[inline(never)]
    pub fn hover(&self) -> u8 {
        if (8..40).contains(&self.y) {
            if (12..112).contains(&self.x) {
                return 11;
            }
            if (247..526).contains(&self.x) {
                return ((self.x - 247) / 31) as u8 + 1;
            }
            if (665..780).contains(&self.x) {
                return 10;
            }
        }
        if self.style & 2 == 0 && (520..583).contains(&self.y) && (216..584).contains(&self.x) {
            return ((self.x - 216) / 92) as u8 + 12;
        }
        0
    }
    #[inline(never)]
    fn close_hit(&self) -> bool {
        let (x, y, _, _) = panel_bounds(self.panel);
        (x + 12..x + 39).contains(&i32::from(self.x))
            && (y + 9..y + 36).contains(&i32::from(self.y))
    }
    pub fn input(&mut self, word: u64) -> bool {
        if word == 0x10003 || word == 0x20003 {
            return true;
        }
        if word >> 16 == 3 {
            let x = (self.x + word as i8 as i16).clamp(0, 799);
            let y = (self.y + (word >> 8) as i8 as i16).clamp(0, 599);
            let moved = (x, y) != (self.x, self.y);
            self.x = x;
            self.y = y;
            return moved;
        }
        let old = (self.page, self.panel, self.style);
        if word == 0x20100 {
            let hit = self.hover();
            if (1..=9).contains(&hit) {
                self.page = hit - 1;
                self.panel = 0;
            } else if hit == 10 {
                self.panel = if self.panel == 2 { 0 } else { 2 };
            } else if hit == 11 {
                self.panel = if self.panel == 3 { 0 } else { 3 };
            } else if hit >= 12 {
                self.panel = hit - 12;
            } else if self.panel != 0 && self.close_hit() {
                self.panel = 0;
            } else if self.panel == 2
                && (442..768).contains(&self.x)
                && (157..199).contains(&self.y)
            {
                self.style ^= 1;
            } else if self.panel == 2
                && (442..768).contains(&self.x)
                && (255..297).contains(&self.y)
            {
                self.style ^= 2;
            } else if self.panel == 2
                && (!(430..780).contains(&self.x) || !(57..314).contains(&self.y))
            {
                self.panel = 0;
            } else if self.panel == 1
                && (176..612).contains(&self.x)
                && (177..403).contains(&self.y)
            {
                let x = self.x - 176;
                let y = self.y - 177;
                if x % 150 < 136 && y % 80 < 66 {
                    self.page = ((y / 80) * 3 + x / 150) as u8;
                    self.panel = 0;
                }
            }
        } else if word >> 8 == 0x101 {
            match word as u8 {
                0x3a | 0x29 => self.panel = 0,
                0x3b => self.panel = 1,
                0x3c => self.panel = 2,
                0x3d => self.panel = 3,
                0x3e => self.style ^= 1,
                0x3f => self.style ^= 2,
                0x1e..=0x26 => {
                    self.page = (word as u8) - 0x1e;
                    self.panel = 0;
                }
                _ => {}
            }
        }
        old != (self.page, self.panel, self.style)
    }
}
