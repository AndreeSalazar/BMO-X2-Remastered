//! Campo de escritura Q35. Solo usa el lector y el prestamo de fila existentes.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[path = "../../input/text/src/keyboard.rs"]
#[allow(dead_code)]
mod keyboard;
mod text_glyph;
use call::{Reply, expect, request};
use keyboard::{Edit, Layout, TextEvent, TextInput};

const SIZE: usize = 36;
const PAPER: u32 = 0x211733;
const INK: u32 = 0xd8e3eb;
const CYAN: u32 = 0x52f2ed;

struct Field {
    cells: [u16; SIZE],
    len: usize,
    at: usize,
}

impl Field {
    fn event(&mut self, event: TextEvent) {
        let key = match event {
            TextEvent::Insert(ch) => {
                if self.len < SIZE && (ch as u32) <= 0xffff {
                    let mut i = self.len;
                    while i > self.at {
                        let Some(value) = self.cells.get(i - 1).copied() else {
                            return;
                        };
                        let Some(dst) = self.cells.get_mut(i) else {
                            return;
                        };
                        *dst = value;
                        i -= 1;
                    }
                    let Some(dst) = self.cells.get_mut(self.at) else {
                        return;
                    };
                    *dst = ch as u16;
                    self.len += 1;
                    self.at += 1;
                }
                return;
            }
            TextEvent::Edit { key, .. } => key,
        };
        match key {
            Edit::Left | Edit::Backspace if self.at != 0 => {
                self.at -= 1;
                if key == Edit::Backspace {
                    self.delete();
                }
            }
            Edit::Right if self.at < self.len => self.at += 1,
            Edit::Home => self.at = 0,
            Edit::End => self.at = self.len,
            Edit::Delete => self.delete(),
            _ => {}
        }
    }

    fn delete(&mut self) {
        if self.at < self.len {
            self.len -= 1;
            let mut i = self.at;
            while i < self.len {
                let Some(value) = self.cells.get(i + 1).copied() else {
                    return;
                };
                let Some(dst) = self.cells.get_mut(i) else {
                    return;
                };
                *dst = value;
                i += 1;
            }
            if let Some(dst) = self.cells.get_mut(self.len) {
                *dst = 0;
            }
        }
    }
}

fn note(slot: usize, value: u64) {
    unsafe { (0x402000 as *mut u64).add(slot).write_volatile(value) };
}

fn span(mut x: usize, end: usize, color: u32) {
    let dst = 0x402040 as *mut u32;
    while x < end {
        unsafe { dst.add(x).write_volatile(color) };
        x += 1;
    }
}

fn glyph(x: usize, row: usize, code: u16, color: u32) {
    let bits = text_glyph::row(code, row);
    let mut col = 0;
    while col < 5 {
        if bits & (16 >> col) != 0 {
            span(x + col * 3, x + col * 3 + 3, color);
        }
        col += 1;
    }
}

fn draw(field: &Field, rx: u64, focus: bool, full: bool) {
    let (start, stop) = if full { (0, 600) } else { (185, 235) };
    for y in start..stop {
        span(0, 800, 0x110e20);
        if (185..235).contains(&y) {
            let border = if focus { CYAN } else { 0x695c7e };
            span(64, 736, if y == 185 || y == 234 { border } else { PAPER });
            if (195..222).contains(&y) {
                let row = (y - 195) / 3;
                for (i, code) in field.cells.iter().copied().take(field.len).enumerate() {
                    glyph(73 + i * 18, row, code, INK);
                }
            }
            if focus && (198..222).contains(&y) {
                let x = 70 + field.at * 18;
                span(x, x + 2, CYAN);
            }
        }
        if y == 155 {
            span(64, 736, CYAN);
        }
        expect(request(rx + 4, 8, y as u64, 1), 0);
    }
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else {
        0x10005
    };
    let mut text = TextInput::new(Layout::LatinAmerican);
    let mut field = Field {
        cells: [0; SIZE],
        len: 0,
        at: 0,
    };
    let (mut count, mut focused, mut drawn) = (0u64, false, false);
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                let old = focused;
                match word {
                    0x1013d => focused = true,
                    0x10003 | 0x20003 | 0x40000 | 0x10129 | 0x101e3 | 0x101e7 => focused = false,
                    _ => {}
                }
                text.focus(focused);
                let mut edit = false;
                text.word(word, |event| {
                    field.event(event);
                    edit = true;
                });
                if word == 0x10003 || word == 0x20003 {
                    draw(&field, rx, false, true);
                    drawn = true;
                } else if drawn && (edit || old != focused) {
                    draw(&field, rx, focused, false);
                }
                count += 1;
                note(2, word);
                note(
                    3,
                    field.len as u64 | (field.at as u64) << 8 | (focused as u64) << 16,
                );
                note(0, count);
            }
            Reply(-5 | -6, 0) => {}
            Reply(-2, 0) if rx == 0x10005 => {
                text.focus(false);
                focused = false;
                drawn = false;
                rx = 0x20005;
            }
            _ => unsafe { core::arch::asm!("ud2", options(noreturn)) },
        }
    }
}
