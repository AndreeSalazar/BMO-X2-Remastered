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
    len: u8,
    at: u8,
    anchor: u8,
}

impl Field {
    fn range(&self) -> (u8, u8) {
        (self.at.min(self.anchor), self.at.max(self.anchor))
    }

    fn event(&mut self, event: TextEvent) {
        let (a, b) = self.range();
        let (key, extend) = match event {
            TextEvent::Insert(ch) => {
                if ch as u32 <= 0xffff && (a != b || usize::from(self.len) < SIZE) {
                    self.replace(a, b, Some(ch as u16));
                }
                return;
            }
            TextEvent::Edit { key, extend } => (key, extend),
        };
        match key {
            Edit::SelectAll => {
                self.anchor = 0;
                self.at = self.len;
                return;
            }
            Edit::Backspace if a != b => self.replace(a, b, None),
            Edit::Delete => self.replace(a, if a != b { b } else { (a + 1).min(self.len) }, None),
            Edit::Backspace if a != 0 => self.replace(a - 1, a, None),
            Edit::Left => {
                self.at = if !extend && a != b {
                    a
                } else {
                    self.at.saturating_sub(1)
                }
            }
            Edit::Right => {
                self.at = if !extend && a != b {
                    b
                } else {
                    (self.at + 1).min(self.len)
                }
            }
            Edit::Home => self.at = 0,
            Edit::End => self.at = self.len,
            _ => return,
        }
        if !extend {
            self.anchor = self.at;
        }
    }

    // Desplazar solo dentro del arreglo local. Ningun puntero viene de IPC.
    fn replace(&mut self, a: u8, b: u8, value: Option<u16>) {
        let next = a + u8::from(value.is_some());
        if next > b {
            for src in (b..self.len).rev() {
                let Some(v) = self.cells.get(src as usize).copied() else {
                    return;
                };
                let Some(d) = self.cells.get_mut((src + next - b) as usize) else {
                    return;
                };
                *d = v;
            }
        } else {
            for src in b..self.len {
                let Some(v) = self.cells.get(src as usize).copied() else {
                    return;
                };
                let Some(d) = self.cells.get_mut((src + next - b) as usize) else {
                    return;
                };
                *d = v;
            }
        }
        if let Some(v) = value {
            let Some(d) = self.cells.get_mut(a as usize) else {
                return;
            };
            *d = v;
        }
        self.len = self.len + next - b;
        self.at = next;
        self.anchor = next;
    }
}

#[inline(never)]
fn note(slot: usize, value: u64) {
    unsafe { (0x402000 as *mut u64).add(slot).write_volatile(value) };
}

#[inline(never)]
fn state(field: &Field, focused: bool) {
    note(
        3,
        field.len as u64
            | (field.at as u64) << 8
            | (focused as u64) << 16
            | (field.anchor as u64) << 24,
    );
}

#[inline(never)]
fn span(mut x: usize, end: usize, color: u32) {
    let dst = 0x402040 as *mut u32;
    while x < end {
        unsafe { dst.add(x).write_volatile(color) };
        x += 1;
    }
}

#[inline(never)]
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

#[inline(never)]
fn draw(field: &Field, rx: u64, focus: bool, full: bool) {
    let (start, stop) = if full { (0, 600) } else { (185, 235) };
    for y in start..stop {
        span(0, 800, 0x110e20);
        if (185..235).contains(&y) {
            let border = if focus { CYAN } else { 0x695c7e };
            span(64, 736, if y == 185 || y == 234 { border } else { PAPER });
            if (195..223).contains(&y) {
                let row = (y - 195) / 4;
                for (i, code) in field
                    .cells
                    .iter()
                    .copied()
                    .take(field.len as usize)
                    .enumerate()
                {
                    glyph(73 + i * 18, row, code, INK);
                }
            }
            if focus && (198..222).contains(&y) {
                let x = 70 + field.at as usize * 18;
                span(x, x + 2, CYAN);
            }
            if focus && y == 226 {
                let (a, b) = field.range();
                span(70 + a as usize * 18, 70 + b as usize * 18, CYAN);
            }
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
        anchor: 0,
    };
    let mut repeat = 0u8;
    let (mut count, mut focused) = (0u64, false);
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
                if !focused || word == 0x1002a || (word & !255 == 0x10100 && word != 0x1012a) {
                    repeat = 0;
                }
                let mut edit = false;
                text.word_latin(word, |event| {
                    if word == 0x1012a
                        && matches!(
                            event,
                            TextEvent::Edit {
                                key: Edit::Backspace,
                                ..
                            }
                        )
                    {
                        repeat = 7;
                    }
                    field.event(event);
                    edit = true;
                });
                if word == 0x10003 || word == 0x20003 {
                    draw(&field, rx, false, true);
                } else if edit || old != focused {
                    draw(&field, rx, focused, false);
                }
                count += 1;
                note(2, word);
                state(&field, focused);
                note(0, count);
            }
            Reply(-5, 0) if repeat != 0 => {
                if field.at == 0 && field.anchor == 0 {
                    repeat = 0;
                } else if repeat == 1 {
                    field.event(TextEvent::Edit {
                        key: Edit::Backspace,
                        extend: false,
                    });
                    draw(&field, rx, focused, false);
                    state(&field, focused);
                } else {
                    repeat -= 1;
                }
            }
            Reply(-5, 0) => {}
            Reply(-6, 0) => {
                repeat = 0;
            }
            Reply(-2, 0) if rx == 0x10005 => {
                text.focus(false);
                focused = false;
                repeat = 0;
                rx = 0x20005;
            }
            _ => unsafe { core::arch::asm!("ud2", options(noreturn)) },
        }
    }
}
