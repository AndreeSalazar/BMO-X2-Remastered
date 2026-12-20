//! Campo de escritura Q35. Solo usa el lector y el prestamo de fila existentes.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[path = "../../input/text/src/field.rs"]
mod field;
#[path = "../../input/text/src/keyboard.rs"]
#[allow(dead_code)]
mod keyboard;
#[cfg(not(text_fonts))]
mod text_glyph;
#[cfg(text_fonts)]
mod text_fonts;
use call::{Reply, expect, request};
use field::{Field, SIZE};
use keyboard::{Edit, Layout, TextEvent, TextInput};

#[path = "../style/palette.rs"]
#[allow(dead_code)]
mod palette;
use palette::{BASE,BAR,BORDER,FOCUS as CYAN,INK,SURFACE as PAPER};
// Cinco glifos propios de 5x7, con una columna de separacion.
#[cfg(not(text_fonts))]
const TITLE: [u32; 7] = [0x1f000100, 0x4000100, 0x43917ce, 0x444a111, 0x47c4111, 0x440a151, 0x43d108e];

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

#[cfg(not(text_fonts))]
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

#[cfg(text_fonts)]
#[inline(never)]
fn font_row(field: &Field, y: usize) {
    for (i, &code) in field.cells.iter().take(field.len as usize).enumerate() {
        let mut bits = text_fonts::row(code, y);
        let mut x = 73 + i * STEP;
        while bits != 0 {
            if bits & 1 != 0 {
                span(x, x + 1, INK);
            }
            bits >>= 1;
            x += 1;
        }
    }
}

#[cfg(text_fonts)]
#[inline(never)]
#[unsafe(export_name="app_worker")]
pub extern "C" fn unused_worker() -> ! {
    // El banco no crea instancias ni publica superficies de aplicaciones.
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}

#[cfg(text_fonts)]
const STEP: usize = 12;
#[cfg(not(text_fonts))]
const STEP: usize = 18;

#[inline(never)]
fn draw(field: &Field, rx: u64, focus: bool, rows: (usize, usize)) {
    for y in rows.0..rows.1 {
        span(0, 800, BASE);
        if (151..245).contains(&y) {
            let border = if focus { CYAN } else { BORDER };
            span(63, 737, border);
            if y != 151 && y != 244 {
                span(64, 736, if y < 186 { BAR } else { PAPER });
            }
            #[cfg(not(text_fonts))]
            if (161..175).contains(&y) {
                let mut bits = TITLE[(y - 161) / 2];
                let mut x = 137;
                while bits != 0 {
                    if bits & 1 != 0 {
                        span(x, x + 2, INK);
                    }
                    bits >>= 1;
                    x -= 2;
                }
            }
            if (165..171).contains(&y) {
                span(714, 720, border);
            }
            #[cfg(text_fonts)]
            if (157..179).contains(&y) {
                for x in 0..48 {
                    let shade = text_fonts::title(y - 157, x);
                    if shade != 0 { span(80 + x, 81 + x, *text_fonts::TITLE_SHADES.get(shade).unwrap_or(&INK)); }
                }
            }
            #[cfg(text_fonts)]
            if (198..217).contains(&y) {
                font_row(field, y - 198);
            }
            #[cfg(not(text_fonts))]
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
                let x = 70 + field.at as usize * STEP;
                span(x, x + 2, CYAN);
            }
            if focus && y == 226 {
                let (a, b) = field.range();
                span(70 + a as usize * STEP, 70 + b as usize * STEP, CYAN);
            }
        }
        expect(request(rx + 4, 8, y as u64, 1), 0);
    }
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(#[cfg(text_fonts)] reply: u64) -> ! {
    #[cfg(text_fonts)]
    if reply != 0 { unused_worker() }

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
                // Una nueva transicion de teclado invalida la repeticion anterior.
                if !focused || word >> 16 == 1 {
                    repeat = 0;
                }
                let mut edit = false;
                text.word_latin(word, |event| {
                    if let TextEvent::Edit { key, extend } = event {
                        repeat = match key {
                            Edit::Backspace => 7,
                            Edit::Left if extend => 15,
                            Edit::Right if extend => 23,
                            _ => 0,
                        };
                    }
                    field.event(event);
                    edit = true;
                });
                if word == 0x10003 || word == 0x20003 {
                    draw(&field, rx, false, (0, 600));
                } else if old != focused {
                    draw(&field, rx, focused, (151, 245));
                } else if edit {
                    draw(&field, rx, focused, (195, 227));
                }
                count += 1;
                note(2, word);
                state(&field, focused);
                note(0, count);
            }
            Reply(-5, 0) if repeat != 0 => {
                if repeat & 7 != 1 {
                    repeat -= 1;
                    continue;
                }
                match repeat {
                    1 if field.at != 0 || field.anchor != 0 => field.event(TextEvent::Edit {
                        key: Edit::Backspace,
                        extend: false,
                    }),
                    9 if field.at != 0 => field.at -= 1,
                    17 if field.at < field.len => field.at += 1,
                    _ => {
                        repeat = 0;
                        continue;
                    }
                }
                draw(&field, rx, focused, (195, 227));
                state(&field, focused);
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
