//! Native Ring 3 window manager: geometry and focus, no direct authority.
#![forbid(unsafe_code)]
pub const W: i32 = 310;
pub const H: i32 = 244;

#[derive(Clone, Copy)]
pub struct Window {
    pub token: u32,
    pub previous: u32,
    pub seq: u8,
    pub minimized: bool,
    pub maximized: bool,
    pub x: i32,
    pub y: i32,
    saved_x: i32,
    saved_y: i32,
}
impl Window {
    const fn new(x: i32, y: i32) -> Self {
        Self {
            token: 0,
            previous: 0,
            seq: 0,
            minimized: false,
            maximized: false,
            x,
            y,
            saved_x: 16,
            saved_y: 60,
        }
    }
    pub fn size(&self) -> (i32, i32) {
        if self.maximized { (768, 464) } else { (W, H) }
    }
    fn zoom(&mut self) {
        core::mem::swap(&mut self.x, &mut self.saved_x);
        core::mem::swap(&mut self.y, &mut self.saved_y);
        self.maximized = !self.maximized;
    }
    pub fn contains(&self, x: i32, y: i32) -> bool {
        let (ww, wh) = self.size();
        self.token != 0
            && !self.minimized
            && (0..ww).contains(&(x - self.x))
            && (0..wh).contains(&(y - self.y))
    }
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Action {
    None,
    Open(u8),
    Close(u8),
    Update(u8),
    TestFault(u8),
    Paint,
    Layout,
}
pub struct Manager {
    pub windows: [Window; 2],
    pub focus: usize,
    pub error: u64,
    pub pulse: u8,
    pub motion: u8,
    pub reduced: bool,
    pub x: i32,
    pub y: i32,
    drag: u8,
}
impl Manager {
    pub const fn new() -> Self {
        Self {
            windows: [Window::new(96, 106), Window::new(386, 220)],
            focus: 0,
            error: 0,
            pulse: 0,
            motion: 0,
            reduced: false,
            x: 400,
            y: 300,
            drag: 0,
        }
    }
    pub fn dragging(&self) -> bool {
        self.drag != 0
    }
    pub fn hit(&self) -> Option<usize> {
        let i = self.focus;
        if self
            .windows
            .get(i)
            .is_some_and(|w| w.contains(self.x, self.y))
        {
            Some(i)
        } else if self
            .windows
            .get(1 - i)
            .is_some_and(|w| w.contains(self.x, self.y))
        {
            Some(1 - i)
        } else {
            None
        }
    }
    // 2/3,4/5: shrinking; 6/7,8/9: restoring. Low bit is the slot.
    fn minimize(&mut self, i: usize) -> Action {
        if let Some(w) = self.windows.get_mut(i) {
            w.minimized = true;
            self.focus = 1 - i;
            self.motion = if self.reduced { 0 } else { 2 + i as u8 };
        }
        Action::Layout
    }
    fn zoom(&mut self, i: usize) -> Action {
        if let Some(w) = self.windows.get_mut(i) {
            w.zoom();
        }
        self.motion = 0;
        self.drag = 0;
        Action::Layout
    }
    fn toggle_effect(&mut self) -> Action {
        self.reduced = !self.reduced;
        self.pulse = 0;
        self.motion = 0;
        Action::Paint
    }
    #[inline(never)]
    pub fn input(&mut self, word: u64) -> Action {
        use Action::*;
        if word == 0x10003 || word == 0x20003 {
            return Paint;
        }
        if word >> 16 == 3 {
            let x = (self.x + i32::from(word as i8)).clamp(0, 799);
            let y = (self.y + i32::from((word >> 8) as i8)).clamp(0, 599);
            if (x, y) == (self.x, self.y) {
                return None;
            }
            if self.drag != 0 {
                let i = usize::from(self.drag - 1);
                let Some(w) = self.windows.get_mut(i) else {
                    return Paint;
                };
                w.x = (w.x + x - self.x).clamp(8, 792 - W);
                w.y = (w.y + y - self.y).clamp(48, 524 - H);
            }
            if self.pulse >= 2 {
                self.pulse = 0;
            }
            self.x = x;
            self.y = y;
            return Paint;
        }
        if word == 0x20000 {
            self.drag = 0;
            if self.pulse == 1 {
                self.pulse = 2;
                return Paint;
            }
            return None;
        }
        if word == 0x20100 {
            if self.drag != 0 {
                return None;
            }
            self.motion = 0;
            if !self.reduced {
                self.pulse = 1;
            }
            if (536..578).contains(&self.y) && (164..636).contains(&self.x) {
                if self.x >= 464 {
                    return self.toggle_effect();
                }
                return Open(((self.x - 164) / 150) as u8);
            }
            if let Some(i) = self.hit() {
                self.focus = i;
                let Some(w) = self.windows.get(i) else {
                    return None;
                };
                let (rx, ry) = (self.x - w.x, self.y - w.y);
                if (9..38).contains(&ry) {
                    match rx {
                        9..=37 => return Close(i as u8),
                        38..=65 => return self.minimize(i),
                        66..=93 => return self.zoom(i),
                        _ => {}
                    }
                }
                if ry < 42 {
                    if !w.maximized {
                        self.drag = i as u8 + 1;
                    }
                    return Paint;
                }
                return Update(i as u8);
            }
            if self.pulse != 0 {
                return Paint;
            }
        }
        if (0x1013c..=0x10140).contains(&word)
            && !self
                .windows
                .get(self.focus)
                .is_some_and(|w| w.token != 0 && !w.minimized)
        {
            return None;
        }
        match word {
            0x1013a => Open(0),
            0x1013b => Open(1),
            0x1013c => Close(self.focus as u8),
            0x1013d => Update(self.focus as u8),
            0x1013e => self.minimize(self.focus),
            0x1013f => self.zoom(self.focus),
            0x10140 => TestFault(self.focus as u8),
            0x10141 => self.toggle_effect(),
            _ => None,
        }
    }
    pub fn closed(&mut self, i: usize) {
        let Some(w) = self.windows.get_mut(i) else {
            return;
        };
        w.previous = w.token;
        w.token = 0;
        w.seq = 0;
        w.minimized = false;
        if w.maximized {
            w.zoom();
        }
        self.motion = 0;
        self.drag = 0;
        self.focus = 1 - i;
    }
}
