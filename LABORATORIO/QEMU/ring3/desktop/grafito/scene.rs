//! Native BMO graphic shell. No Linux, Vulkan, DRM, KMS or Wayland.
#![forbid(unsafe_code)]
include!(env!("BMO_GRAFITO_FONT"));

#[path = "cursor.rs"]
mod cursor;
#[path = "icons.rs"]
#[allow(dead_code)]
pub(crate) mod icons;
use crate::state::{Desk, panel_bounds};
use crate::theme::*;

pub struct Canvas<'a> {
    pub line: &'a mut [u32; 800],
    pub y: i32,
}
impl Canvas<'_> {
    #[inline(never)]
    pub(crate) fn span(&mut self, x: i32, end: i32, color: u32) {
        if let Some(pixels) = self.line.get_mut(x.max(0) as usize..end.min(800) as usize) {
            for pixel in pixels {
                *pixel = color;
            }
        }
    }
    pub(crate) fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        if ((self.y - y) as u32) < h as u32 {
            self.span(x, x + w, color)
        }
    }
    #[inline(never)]
    pub(crate) fn rounded(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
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
    pub(crate) fn capsule(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        self.rounded(x, y, w, h, RIM);
        self.rounded(x + 1, y + 1, w - 2, h - 2, color);
    }
    #[inline(never)]
    fn mix(bg: u32, fg: u32, a: u32) -> u32 {
        let n = 4 - a;
        ((((bg & 0xff00ff) * n + (fg & 0xff00ff) * a) >> 2) & 0xff00ff)
            | ((((bg & 0xff00) * n + (fg & 0xff00) * a) >> 2) & 0xff00)
    }
    #[inline(never)]
    pub(crate) fn word(&mut self, label: usize, mut x: i32, y: i32, _bg: u32, color: u32) {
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
                let index = DATA.get(off + (row - top) as usize).copied().unwrap_or(0) as usize;
                let mut bits = u32::from(ROW_LOW.get(index).copied().unwrap_or(0));
                if index >= WIDE {
                    bits |= u32::from(ROW_HIGH.get(index - WIDE).copied().unwrap_or(0)) << 16;
                }
                for j in 0..w {
                    let shade = bits & 3;
                    bits >>= 2;
                    if shade != 0 {
                        if let Some(px) = self.line.get_mut((x + j) as usize) {
                            *px = Self::mix(*px, color, if shade == 3 { 4 } else { shade * 2 - 1 });
                        }
                    }
                }
            }
            x += w;
        }
    }
    #[inline(never)]
    pub(crate) fn diamond(&mut self, cx: i32, cy: i32, r: i32, color: u32) {
        let d = r - (self.y - cy).abs();
        if d >= 0 {
            self.span(cx - d, cx - d + 1, color);
            self.span(cx + d, cx + d + 1, color);
        }
    }
    #[inline(never)]
    pub(crate) fn background(&mut self) {
        // Static, low-cost graphite aurora. Bounded rows, no blur pass or animation.
        let y = self.y;
        let c1 = 115 + y / 3;
        let c2 = 740 - y / 4;
        for (i, pixel) in self.line.iter_mut().enumerate() {
            let x = i as i32;
            let a = (115 - (x - c1).abs() / 2).max(0) as u32;
            let b = (140 - (x - c2).abs() / 2).max(0) as u32;
            *pixel = BG + ((a / 12 + b / 5) << 16) + ((a / 5 + b / 12) << 8) + a / 3 + b / 4;
        }
    }
    #[allow(dead_code)]
    #[inline]
    pub(crate) fn glyph(&mut self, rows: &[u32; 16], x: i32, y: i32, color: u32) {
        if let Some(&bits) = rows.get((self.y - y) as usize) {
            self.sprite(x, bits, color);
        }
    }
    #[inline(never)]
    fn expand_pairs(bits: u32) -> u32 {
        let a = (bits | (bits << 8)) & 0x00ff00ff;
        let a = (a | (a << 4)) & 0x0f0f0f0f;
        let a = (a | (a << 2)) & 0x33333333;
        a | (a << 2)
    }
    #[inline(never)]
    fn glyph_big(&mut self, rows: &[u32; 16], x: i32, y: i32, color: u32) {
        if let Some(&bits) = rows.get(((self.y - y) as usize) >> 1) {
            self.sprite(x, Self::expand_pairs(bits & 65535), color);
            self.sprite(x + 16, Self::expand_pairs(bits >> 16), color);
        }
    }
    #[allow(dead_code)]
    pub(crate) fn tint(&mut self, x: i32, color: u32, alpha: u32) {
        if let Some(p) = self.line.get_mut(x as usize) {
            *p = Self::mix(*p, color, alpha);
        }
    }
    // Original silhouette, high-contrast rim and dark interior. Hotspot (0,0).
    // Rows encode a 14x20 arrow including the diagonal stem.
    #[inline(never)]
    pub(crate) fn pointer(&mut self, x: i32, y: i32, active: bool) {
        let Some(&bits) = cursor::ROWS.get((self.y - y) as usize) else {
            return;
        };
        self.sprite(x, bits, if active { CYAN } else { INK });
    }
    #[allow(dead_code)]
    pub(crate) fn move_pointer(&mut self, x: i32, y: i32) {
        if let Some(&bits) = cursor::MOVE_ROWS.get((self.y - y + 7) as usize) {
            self.sprite(x - 7, bits, CYAN);
        }
    }
    #[inline(never)]
    pub(crate) fn sprite(&mut self, x: i32, mut bits: u32, rim: u32) {
        let mut xx = x;
        while bits != 0 {
            let shade = bits & 3;
            if shade != 0 {
                if let Some(px) = self.line.get_mut(xx as usize) {
                    *px = match shade {
                        1 => rim,
                        2 => 0x07090d,
                        _ => Self::mix(*px, rim, 2),
                    };
                }
            }
            xx += 1;
            bits >>= 2;
        }
    }
    #[inline(never)]
    pub fn draw(&mut self, d: &Desk) {
        if d.style & 1 != 0 {
            self.span(0, 800, BG);
        } else {
            self.background();
        }
        let hover = d.hover();
        // Top matte graphite bar, exact workspace and controls hitboxes.
        self.rect(0, 0, 800, 48, CHROME);
        self.rect(0, 47, 800, 1, RIM);
        if hover == 11 {
            self.rounded(12, 8, 100, 32, CARD);
        }
        self.diamond(25, 23, 12, CYAN);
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
            self.diamond(400, 251, 29, VIOLET);
            self.diamond(400, 251, 18, INK);
            self.word(17, 400 - i32::from(WIDTHS[17]) / 2, 309, 0x14171e, INK);
        }
        if d.panel != 0 {
            let (x, y, w, h) = panel_bounds(d.panel);
            self.rounded(x - 6, y - 3, w + 12, h + 14, 0x10131c);
            self.capsule(x, y, w, h, CHROME);
            let title = match d.panel {
                1 => 14,
                2 => 12,
                _ => 16,
            };
            self.word(
                title,
                x + (w - i32::from(WIDTHS[title])) / 2,
                y + 16,
                CHROME,
                INK,
            );
            self.rect(x + 1, y + 42, w - 2, 1, RIM);
            // Only the functioning close control is shown, not fake traffic lights.
            self.rounded(x + 18, y + 15, 14, 14, CLOSE);
            let cross = self.y - (y + 19);
            if (0..6).contains(&cross) {
                self.span(x + 22 + cross, x + 23 + cross, CHROME);
                self.span(x + 27 - cross, x + 28 - cross, CHROME);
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
                    let id = match i {
                        1 if d.style & 1 != 0 => 31,
                        3 if d.style & 2 != 0 => 32,
                        _ => 23 + i as usize,
                    };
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
        if d.style & 2 == 0 {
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
                self.glyph_big(
                    match i {
                        0 => &icons::HOME,
                        1 => &icons::GRID,
                        2 => &icons::SLIDERS,
                        _ => &icons::SCREEN,
                    },
                    x + 28,
                    522,
                    if i as u8 == d.panel { CYAN } else { INK },
                );
                self.word(
                    13 + i,
                    x + 44 - i32::from(WIDTHS[13 + i]) / 2,
                    558,
                    bg,
                    if i as u8 == d.panel { CYAN } else { INK },
                );
            }
        }
        self.pointer(i32::from(d.x), i32::from(d.y), hover != 0);
    }
}
