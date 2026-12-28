//! Compact diagnostic scene, rendered only by the CPL3 raster service.
#![forbid(unsafe_code)]
use crate::{
    scene::{Canvas, icons},
    state::{Desk, panel_bounds},
    theme::*,
};

pub fn draw(c: &mut Canvas<'_>, d: &Desk) {
    if d.style & 1 != 0 {
        c.span(0, 800, BG);
    } else {
        c.background();
    }
    let hover = d.hover();
    c.rect(0, 0, 800, 48, CHROME);
    c.rect(0, 47, 800, 1, RIM);
    c.diamond(25, 23, 10, CYAN);
    c.word(0, 46, 16, CHROME, INK);
    c.word(1, 128, 16, CHROME, MUTED);
    for i in 0..9 {
        let x = 247 + i * 31;
        let active = i == i32::from(d.page);
        c.rounded(x, 10, 27, 30, if active { 0x25424d } else { CHROME });
        c.word(
            3 + i as usize,
            x + 5,
            17,
            CHROME,
            if active { CYAN } else { MUTED },
        );
    }
    c.capsule(665, 9, 115, 31, CARD);
    c.word(12, 681, 16, CARD, INK);
    if d.panel == 0 || d.panel == 2 {
        c.diamond(400, 251, 42, CYAN);
        c.diamond(400, 251, 29, VIOLET);
        c.word(17, 326, 309, BG, INK);
    }
    if d.panel != 0 {
        let (x, y, w, h) = panel_bounds(d.panel);
        c.capsule(x, y, w, h, CHROME);
        c.word(
            match d.panel {
                1 => 14,
                2 => 12,
                _ => 16,
            },
            x + 64,
            y + 16,
            CHROME,
            INK,
        );
        c.rounded(x + 18, y + 15, 14, 14, CLOSE);
        c.rect(x + 1, y + 42, w - 2, 1, RIM);
        if d.panel == 1 {
            for i in 0..9 {
                let x = 176 + i % 3 * 150;
                let y = 177 + i / 3 * 80;
                c.capsule(
                    x,
                    y,
                    136,
                    66,
                    if i == i32::from(d.page) {
                        0x25424d
                    } else {
                        CARD
                    },
                );
                c.word(3 + i as usize, x + 13, y + 10, CARD, INK);
            }
        } else if d.panel == 2 {
            for i in 0..4 {
                let y = 108 + i * 49;
                c.capsule(442, y, 326, 42, CARD);
                c.word(19 + i as usize, 465, y + 13, CARD, INK);
                let label = match i {
                    1 if d.style & 1 != 0 => 31,
                    3 if d.style & 2 != 0 => 32,
                    _ => 23 + i as usize,
                };
                c.word(label, 620, y + 13, CARD, CYAN);
            }
        } else {
            c.capsule(174, 177, 452, 82, CARD);
            c.word(27, 192, 195, CARD, INK);
            c.word(28, 192, 221, CARD, MUTED);
            c.capsule(174, 278, 452, 82, CARD);
            c.word(29, 192, 296, CARD, INK);
            c.word(30, 192, 322, CARD, MUTED);
        }
    }
    if d.style & 2 == 0 {
        c.capsule(208, 515, 384, 70, CHROME);
        for (i, icon) in [&icons::HOME, &icons::GRID, &icons::SLIDERS, &icons::SCREEN]
            .into_iter()
            .enumerate()
        {
            let x = 216 + i as i32 * 92;
            let active = i == usize::from(d.panel);
            c.rounded(x + 23, 520, 42, 36, if active { 0x25424d } else { CARD });
            c.glyph(icon, x + 36, 530, if active { CYAN } else { INK });
            c.word(13 + i, x + 15, 558, CHROME, INK);
        }
    }
    c.pointer(i32::from(d.x), i32::from(d.y), hover != 0);
}
