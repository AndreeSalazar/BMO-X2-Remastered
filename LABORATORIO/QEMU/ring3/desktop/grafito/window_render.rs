//! Pure scanline compositor: no INVOKE, no mapped pages, no app authority.
#![forbid(unsafe_code)]
use crate::{
    scene::{Canvas, icons},
    theme::*,
    windows::Manager,
};

#[inline(never)]
fn tile(c: &mut Canvas<'_>, pixels: &[[u8; 3]; 32], x: i32, y: i32, unit: i32) {
    let yy = c.y - y;
    if yy >= 0 && yy < unit * 8 {
        let row = (yy / (unit * 2)) as usize * 8;
        for col in 0..8 {
            let color = pixels
                .get(row + col)
                .map(|&[b, g, r]| u32::from_le_bytes([b, g, r, 0]))
                .unwrap_or(BG);
            let xx = x + col as i32 * unit;
            c.span(xx, xx + unit, color);
        }
    }
}
#[inline(never)]
pub fn paint(c: &mut Canvas<'_>, m: &Manager, pixels: &[[[u8; 3]; 32]; 2]) {
    c.background();
    c.rect(0, 0, 800, 48, CHROME);
    c.rect(0, 47, 800, 1, RIM);
    c.diamond(25, 23, 10, CYAN);
    c.word(0, 46, 16, CHROME, INK);
    for i in [1 - m.focus, m.focus] {
        let Some(w) = m.windows.get(i) else { continue };
        if w.token == 0 {
            continue;
        }
        let Some(pixel_tile) = pixels.get(i) else {
            continue;
        };
        let (ww, wh) = w.size();
        if m.motion >= 2 && usize::from(m.motion & 1) == i {
            let small = (4..8).contains(&m.motion);
            let shift = if small { 2 } else { 1 };
            let tx = 200 + i as i32 * 150;
            let x = tx + ((w.x - tx) >> shift);
            let y = 536 + ((w.y - 536) >> shift);
            c.capsule(x, y, 310 >> shift, 244 >> shift, CHROME);
            let (dx, dy, unit) = if small { (22, 14, 4) } else { (41, 25, 9) };
            tile(c, pixel_tile, x + dx, y + dy, unit);
            continue;
        }
        if w.minimized {
            continue;
        }

        let (x, y) = (w.x, w.y);
        let active = i == m.focus;
        c.rounded(x, y, ww, wh, if active { CYAN } else { RIM });
        c.rounded(x + 1, y + 1, ww - 2, wh - 2, CHROME);
        c.rect(x + 1, y + 42, ww - 2, 1, RIM);
        for (j, color) in [CLOSE, 0xe6b978, 0x8ad3a2].into_iter().enumerate() {
            c.rounded(x + 16 + j as i32 * 27, y + 15, 14, 14, color);
        }
        let (title_offset, tile_offset, unit) = if w.maximized {
            (345, 232, 38)
        } else {
            (116, 79, 19)
        };
        c.word(5 + i, x + title_offset, y + 15, CHROME, INK);
        tile(c, pixel_tile, x + tile_offset, y + 55, unit);
    }
    c.capsule(164, 536, 472, 42, CHROME);
    for (i, w) in m.windows.iter().enumerate() {
        let x = 184 + i as i32 * 150;
        c.glyph(&icons::SCREEN, x - 10, 548, INK);
        c.word(5 + i, x + 14, 549, CHROME, INK);
        if w.minimized {
            c.rect(x + 86, 553, 5, 5, 0xe6b978);
        }
    }
    c.word(10, 465, 549, CHROME, if m.reduced { MUTED } else { CYAN });
    pointer_fx(c, m);
}

#[inline(never)]
fn pointer_fx(c: &mut Canvas<'_>, m: &Manager) {
    // Drag pointer uses the same hotspot as normal selection.
    if m.dragging() {
        c.move_pointer(m.x, m.y);
        return;
    }
    // A coverage-weighted ring, independent of the pointer coordinate.
    if m.pulse != 0 {
        let radius = if m.pulse == 3 { 12 } else { 8 };
        let dy = (c.y - m.y).abs();
        if dy <= radius {
            let color = match m.pulse {
                1 => CYAN,
                2 => 0x709eac,
                _ => 0x44606e,
            };
            let mut dx = radius;
            while dx * dx + dy * dy > radius * radius {
                dx -= 1;
            }
            c.span(m.x - dx, m.x - dx + 1, color);
            c.span(m.x + dx, m.x + dx + 1, color);
            if dx > 1 {
                c.tint(m.x - dx + 1, color, 2);
                c.tint(m.x + dx - 1, color, 2);
            }
        }
    }
    c.pointer(m.x, m.y, m.pulse == 1);
}
