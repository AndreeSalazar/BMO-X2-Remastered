//! La posicion y el foco pertenecen al espacio. Las teclas y botones al asiento.
#![forbid(unsafe_code)]

#[derive(Clone, Copy)]
pub struct Seat {
    pub x: i16,
    pub y: i16,
    pub panel: u8,
}

const CENTER: Seat = Seat { x: 400, y: 300, panel: 0 };

pub struct Spaces {
    held: u16,
    pub page: u8,
    saved: [Seat; 9],
    #[cfg(apps)]
    pub tokens: [u32; 9],
}

impl Default for Spaces {
    fn default() -> Self {
        Self { held: 0, page: 0, saved: [CENTER; 9],
               #[cfg(apps)] tokens: [0; 9] }
    }
}

impl Spaces {
    #[cfg(apps)]
    pub fn close_session(&mut self) {
        self.tokens = [0;9];
    }

    #[cfg(apps)]
    pub fn active(&self) -> bool {
        self.tokens.get(self.page as usize).copied().unwrap_or(0)!=0
    }

    #[cfg(app_doom_preview)]
    pub fn super_held(&self) -> bool { self.held & 0x600 != 0 }

    #[cfg(apps)]
    pub fn left_held(&self) -> bool { self.held & (1<<14) != 0 }

    pub fn seat(&self) -> &Seat {
        self.saved.get(self.page as usize).unwrap_or(&CENTER)
    }

    pub fn release(&mut self) {
        self.held = 0;
    }

    pub fn input(&mut self, word: u64) -> bool {
        let Some(s) = self.saved.get_mut(self.page as usize) else { return false };
        if word >> 16 == 3 {
            let x = (s.x + word as i8 as i16).clamp(0,799);
            let y = (s.y + (word >> 8) as i8 as i16).clamp(0,599);
            let moved = x != s.x || y != s.y;
            s.x = x;
            s.y = y;
            return moved;
        }
        let code = word as u8;
        let id = if word == 0x20100 || word == 0x20000 {
            14
        } else if word >> 9 == 0x80 {
            match code {
                0x59..=0x61 => code - 0x59,
                #[cfg(app_doom_preview)]
                0x1e => 15,
                0xe3 => 9,
                0xe7 => 10,
                #[cfg(not(app_doom_preview))]
                0x3b | 0x3c => code - 0x3b + 11,
                #[cfg(not(app_doom_preview))]
                0x29 => 13,
                _ => return false,
            }
        } else { return false };
        let bit = 1u16 << id;
        if word & 256 == 0 {
            self.held &= !bit;
            return false;
        }
        let old = self.held;
        self.held |= bit;
        if old & bit != 0 { return false; }
        let target = match id {
            0..=8 if old & 0x600 != 0 => id,
            #[cfg(app_doom_preview)]
            15 if old & 0x600 != 0 => 0,
            11..=13 => id,
            #[cfg(not(app_doom_preview))]
            14 if s.y < 48 && (514..638).contains(&s.x) => 11,
            #[cfg(not(app_doom_preview))]
            14 if s.y < 48 && (654..790).contains(&s.x) => 12,
            14 if (529..569).contains(&s.y) && (177..621).contains(&s.x) => {
                let d = (s.x-177) as u16;
                if d%50 >= 44 { return false; }
                (d/50) as u8
            }
            #[cfg(not(app_doom_preview))]
            14 if !(166..634).contains(&s.x) || !(167..375).contains(&s.y) => 13,
            _ => return false,
        };
        if target < 9 {
            let changed = self.page != target;
            self.page = target;
            return changed;
        }
        let panel = if target == 13 || s.panel == target-10 { 0 } else { target-10 };
        let changed = panel != s.panel;
        s.panel = panel;
        changed
    }
}
