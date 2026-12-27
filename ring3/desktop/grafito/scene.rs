//! Native BMO graphic shell. No Linux, Vulkan, DRM, KMS or Wayland.
#![forbid(unsafe_code)]
include!(env!("BMO_GRAFITO_FONT"));

const BG: u32 = 0x0e1118;
const CHROME: u32 = 0x1a202b;
const CARD: u32 = 0x212936;
const RIM: u32 = 0x344053;
const CYAN: u32 = 0x76deed;
const VIOLET: u32 = 0xaf9cf0;
const INK: u32 = 0xe8eef5;
const MUTED: u32 = 0xb2bdcb;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Desk {
    pub page: u8,
    pub panel: u8,
    pub x: i16,
    pub y: i16,
}
impl Desk {
    pub const fn new() -> Self {
        Self {
            page: 0,
            panel: 0,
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
        if (520..583).contains(&self.y) && (216..584).contains(&self.x) {
            return ((self.x - 216) / 92) as u8 + 12;
        }
        0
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
        let old = (self.page, self.panel);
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
            } else if self.panel != 0
                && (if self.panel == 2 {
                    (737..764).contains(&self.x) && (66..93).contains(&self.y)
                } else {
                    (611..638).contains(&self.x) && (117..144).contains(&self.y)
                })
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
        } else if word >> 9 == 0x80 {
            match word as u8 {
                0x3a | 0x29 => self.panel = 0,
                0x3b => self.panel = 1,
                0x3c => self.panel = 2,
                0x3d => self.panel = 3,
                0x1e..=0x26 => {
                    self.page = (word as u8) - 0x1e;
                    self.panel = 0;
                }
                _ => {}
            }
        }
        old != (self.page, self.panel)
    }
}

pub struct Canvas<'a> {
    pub line: &'a mut [u32; 800],
    pub y: i32,
}
impl Canvas<'_> {
    #[inline(never)]
    fn span(&mut self, x: i32, end: i32, color: u32) {
        for i in x.max(0)..end.min(800) {
            if let Some(px) = self.line.get_mut(i as usize) {
                *px = color;
            }
        }
    }
    fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        if ((self.y - y) as u32) < h as u32 {
            self.span(x, x + w, color)
        }
    }
    #[inline(never)]
    fn rounded(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        let d = self.y - y;
        if (d as u32) < h as u32 {
            let inset = match d.min(h - 1 - d) {
                0 => 5,
                1 => 3,
                2 => 2,
                3 => 1,
                _ => 0,
            };
            self.span(x + inset, x + w - inset, color);
        }
    }
    #[inline(never)]
    fn capsule(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        self.rounded(x, y, w, h, RIM);
        self.rounded(x + 1, y + 1, w - 2, h - 2, color);
    }
    fn mix(bg: u32, fg: u32, a: u32) -> u32 {
        let n = 4 - a;
        ((((bg & 0xff00ff) * n + (fg & 0xff00ff) * a) >> 2) & 0xff00ff)
            | ((((bg & 0xff00) * n + (fg & 0xff00) * a) >> 2) & 0xff00)
    }
    #[inline(never)]
    fn word(&mut self, label: usize, mut x: i32, y: i32, bg: u32, color: u32) {
        let row = self.y - y;
        if !(0..16).contains(&row) {
            return;
        }
        let Some([start, end]) = ENDS.get(label..label + 2) else {
            return;
        };
        let Some(ids) = LETTERS.get(*start as usize..*end as usize) else {
            return;
        };
        for id in ids {
            let Some(&g) = GLYPHS.get(*id as usize) else {
                return;
            };
            let off = (g & 4095) as usize;
            let w = ((g >> 12) & 31) as i32;
            let top = ((g >> 17) & 15) as i32;
            let end = (g >> 21) as i32;
            if (top..end).contains(&row) {
                let pitch = (w + 3) / 4;
                for j in 0..w {
                    let at = off + ((row - top) * pitch + j / 4) as usize;
                    let shade =
                        (u32::from(DATA.get(at).copied().unwrap_or(0)) >> ((j & 3) * 2)) & 3;
                    if shade != 0 {
                        self.span(
                            x + j,
                            x + j + 1,
                            Self::mix(
                                self.line.get((x + j) as usize).copied().unwrap_or(bg),
                                color,
                                match shade {
                                    1 => 1,
                                    2 => 3,
                                    _ => 4,
                                },
                            ),
                        );
                    }
                }
            }
            x += w;
        }
    }
    #[inline(never)]
    fn diamond(&mut self, cx: i32, cy: i32, r: i32, color: u32) {
        let d = r - (self.y - cy).abs();
        if d >= 0 {
            self.span(cx - d, cx - d + 1, color);
            self.span(cx + d, cx + d + 1, color);
        }
    }
    #[inline(never)]
    fn background(&mut self) {
        // Static, low-cost graphite aurora. Bounded rows, no blur pass or animation.
        let y = self.y;
        let c1 = 105 + (y - 275) * (y - 275) / 420 + y / 3;
        let c2 = 730 - (y - 420) * (y - 420) / 530;
        for (i, pixel) in self.line.iter_mut().enumerate() {
            let x = i as i32;
            let a = (115 - (x - c1).abs() / 2).max(0) as u32;
            let b = (140 - (x - c2).abs() / 2).max(0) as u32;
            *pixel = BG + ((a / 12 + b / 5) << 16) + ((a / 5 + b / 12) << 8) + a / 3 + b / 4;
        }
    }
    fn icon(&mut self, i: usize, x: i32, y: i32) {
        match i {
            0 => {
                self.diamond(x + 16, y + 15, 12, CYAN);
                self.diamond(x + 16, y + 15, 11, CYAN);
                self.diamond(x + 16, y + 15, 8, INK);
            }
            1 => {
                for k in 0..2 {
                    for j in 0..2 {
                        self.rounded(x + 5 + k * 13, y + 4 + j * 13, 10, 10, VIOLET);
                    }
                }
            }
            2 => {
                self.rect(x + 4, y + 4, 24, 2, INK);
                self.rect(x + 4, y + 25, 24, 2, INK);
                self.rect(x + 4, y + 4, 2, 23, INK);
                self.rect(x + 26, y + 4, 2, 23, INK);
                self.rect(x + 12, y + 29, 10, 2, CYAN);
            }
            _ => {
                for j in 0..3 {
                    self.rect(x + 4, y + 6 + j * 9, 24, 1, MUTED);
                    self.rounded(x + 7 + (j % 2) * 12, y + 3 + j * 9, 5, 6, CYAN);
                }
            }
        }
    }
    #[inline(never)]
    pub fn draw(&mut self, d: &Desk) {
        self.background();
        let hover = d.hover();
        // Top matte graphite bar, exact workspace and controls hitboxes.
        self.rect(0, 0, 800, 48, CHROME);
        self.rect(0, 47, 800, 1, RIM);
        if hover == 11 {
            self.rounded(12, 8, 100, 32, CARD);
        }
        self.diamond(25, 23, 12, CYAN);
        self.diamond(25, 23, 11, CYAN);
        self.diamond(25, 23, 7, VIOLET);
        self.word(0, 46, 16, CHROME, INK);
        self.word(1, 128, 16, CHROME, MUTED);
        for i in 0..9 {
            let x = 247 + i * 31;
            let active = i == i32::from(d.page);
            let bg = if active { 0x25424d } else { CHROME };
            self.rounded(x, 10, 27, 30, bg);
            self.word(
                3 + i as usize,
                x + 5,
                17,
                bg,
                if active { CYAN } else { MUTED },
            );
            if active {
                self.rect(x + 9, 36, 9, 2, CYAN);
            }
        }
        self.word(2, 548, 16, CHROME, MUTED);
        self.capsule(
            665,
            9,
            115,
            31,
            if d.panel == 2 {
                0x25424d
            } else if hover == 10 {
                RIM
            } else {
                CARD
            },
        );
        self.word(12, 681, 16, CARD, INK);

        // A real, event-selected panel; no invented sensors or GPU values.
        if d.panel == 0 || d.panel == 2 {
            self.diamond(400, 251, 42, CYAN);
            self.diamond(400, 251, 41, CYAN);
            self.diamond(400, 251, 29, VIOLET);
            self.diamond(400, 251, 28, VIOLET);
            self.diamond(400, 251, 18, INK);
            self.word(17, 400 - i32::from(WIDTHS[17]) / 2, 309, 0x14171e, INK);
            self.word(18, 400 - i32::from(WIDTHS[18]) / 2, 331, 0x14171e, MUTED);
        }
        if d.panel != 0 {
            let (x, y, w, h) = if d.panel == 2 {
                (430, 57, 350, 257)
            } else {
                (146, 108, 508, 344)
            };
            self.rounded(x - 6, y - 3, w + 12, h + 14, 0x10131c);
            self.capsule(x, y, w, h, CHROME);
            let title = match d.panel {
                1 => 14,
                2 => 12,
                _ => 16,
            };
            self.word(title, x + 26, y + 20, CHROME, INK);
            self.rect(x + 26, y + 42, w - 52, 1, RIM);
            let close = x + w - 43;
            self.rounded(close, y + 9, 27, 27, CARD);
            let cross = self.y - (y + 17);
            if (0..10).contains(&cross) {
                self.span(close + 8 + cross, close + 10 + cross, MUTED);
                self.span(close + 17 - cross, close + 19 - cross, MUTED);
            }
            if d.panel == 1 {
                for i in 0..9 {
                    let x = 176 + (i % 3) * 150;
                    let y = 177 + (i / 3) * 80;
                    let bg = if i == i32::from(d.page) {
                        0x25424d
                    } else {
                        CARD
                    };
                    self.capsule(x, y, 136, 66, bg);
                    self.word(3 + i as usize, x + 13, y + 10, bg, INK);
                    if i == i32::from(d.page) {
                        self.rect(x + 13, y + 43, 30, 3, CYAN);
                    }
                }
            } else if d.panel == 2 {
                for i in 0..4 {
                    let x = 442;
                    let y = 108 + i * 49;
                    self.capsule(x, y, 326, 42, CARD);
                    self.rounded(x + 10, y + 10, 6, 20, if i == 1 { VIOLET } else { CYAN });
                    self.word(19 + i as usize, x + 23, y + 13, CARD, INK);
                    let id = 23 + i as usize;
                    self.word(
                        id,
                        x + 312 - i32::from(WIDTHS[id]),
                        y + 13,
                        CARD,
                        if i == 1 { VIOLET } else { CYAN },
                    );
                }
            } else {
                self.capsule(174, 177, 452, 82, CARD);
                self.word(27, 192, 195, CARD, INK);
                self.word(28, 192, 221, CARD, MUTED);
                self.capsule(174, 278, 452, 82, CARD);
                self.word(29, 192, 296, CARD, INK);
                self.word(30, 192, 322, CARD, MUTED);
            }
        }
        // Dock with four real panel switches. No fake launchers.
        self.rounded(204, 515, 392, 75, 0x10131c);
        self.capsule(208, 515, 384, 70, CHROME);
        for i in 0..4 {
            let x = 216 + i as i32 * 92;
            let bg = if i as u8 == d.panel { 0x25424d } else { CHROME };
            self.rounded(
                x + 23,
                520,
                42,
                36,
                if i as u8 == d.panel {
                    0x25424d
                } else if hover == i as u8 + 12 {
                    RIM
                } else {
                    CARD
                },
            );
            self.icon(i, x + 27, 524);
            self.word(
                13 + i,
                x + 44 - i32::from(WIDTHS[13 + i]) / 2,
                558,
                bg,
                if i as u8 == d.panel { CYAN } else { INK },
            );
            if i as u8 == d.panel {
                self.rect(x + 36, 576, 14, 2, CYAN);
            }
        }
        // Small two-tone pointer with hotspot at the event coordinate.
        let dy = self.y - i32::from(d.y);
        if (0..13).contains(&dy) {
            let x = i32::from(d.x);
            self.span(x, x + (dy / 2 + 2).min(8), 0x07090d);
            self.span(x + 1, x + (dy / 2 + 1).min(7), INK);
        }
    }
}
