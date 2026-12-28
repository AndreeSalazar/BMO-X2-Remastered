//! BMO terminal Q35 reader. Native CPL3 field, REDZ console and scanline IPC.
#![no_std]
#[path = "../../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[path = "../../../../REDZ/console/src/commands.rs"]
#[allow(dead_code)]
mod commands;
#[path = "../../../input/text/src/field.rs"]
mod field;
#[path = "../../../input/text/src/keyboard.rs"]
#[allow(dead_code)]
mod keyboard;
use call::{Reply, expect, request};
use commands::{Command, CommandError, Origin};
use field::{Field, SIZE};
use keyboard::{Edit, TextEvent};
const ATLAS: &[u8; 1484] = include_bytes!(env!("BMO_TERMINAL_FONT"));
const BASE: u32 = 0x101216;

const TITLE: u32 = 0x1b1e24;
const RULE: u32 = 0x32363d;
const INK: u32 = 0xe1e4e9;
const MUTED: u32 = 0x91a6bd;
const CYAN: u32 = 0x5cdded;
const VIOLET: u32 = 0xb9a6fa;
const GOLD: u32 = 0xf1c575;
const GREEN: u32 = 0x73dda8;
const RED: u32 = 0xf3778b;
const STATE: usize = 0x402000;
const ROW: usize = 0x402040;
const HISTORY: usize = 3;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    stop()
}
fn stop() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
fn note(slot: usize, value: u64) {
    unsafe { (STATE as *mut u64).add(slot).write_volatile(value) }
}
#[derive(Clone, Copy)]
struct Line {
    cells: [u8; SIZE],
    len: u8,
    result: u8,
}
impl Line {
    const EMPTY: Self = Self {
        cells: [0; SIZE],
        len: 0,
        result: 0,
    };
}
struct History {
    lines: [Line; HISTORY],
    len: u8,
}
impl History {
    const fn new() -> Self {
        Self {
            lines: [Line::EMPTY; HISTORY],
            len: 0,
        }
    }
    fn put(&mut self, f: &Field, result: u8) {
        let mut pos = usize::from(self.len);
        if pos == HISTORY {
            self.lines[0] = self.lines[1];
            self.lines[1] = self.lines[2];
            pos = HISTORY - 1;
        } else {
            self.len += 1;
        }
        let mut l = Line::EMPTY;
        l.len = f.len;
        l.result = result;
        for (i, c) in f.cells.iter().copied().take(usize::from(f.len)).enumerate() {
            if let Some(dst) = l.cells.get_mut(i) {
                *dst = u8::try_from(c).unwrap_or(b'?');
            }
        }
        if let Some(dst) = self.lines.get_mut(pos) {
            *dst = l;
        }
    }
}
#[inline(never)]
fn span(mut x: usize, end: usize, color: u32) {
    let p = ROW as *mut u32;
    while x < end && x < 800 {
        unsafe { p.add(x).write_volatile(color) };
        x += 1;
    }
}
fn rect(y: usize, top: usize, bottom: usize, left: usize, right: usize, color: u32) {
    if (top..bottom).contains(&y) {
        span(left, right, color)
    }
}
fn glyph_row(code: u8, y: usize) -> u32 {
    let code = match code {
        b'A'..=b'Z' => code - b'A',
        b'a'..=b'z' => code - b'a' + 26,
        b'0'..=b'9' => code - b'0' + 52,
        other => b" $+-./:=>?_~|@"
            .iter()
            .position(|v| *v == other)
            .map_or(71, |i| 62 + i as u8),
    };
    let index = usize::from(ATLAS.get(usize::from(code) * 14 + y).copied().unwrap_or(0));
    u32::from(ATLAS.get(1064 + 2 * index).copied().unwrap_or(0))
        | (u32::from(ATLAS.get(1065 + 2 * index).copied().unwrap_or(0)) << 8)
}
#[inline(never)]
fn text(y: usize, top: usize, x: usize, s: &[u8], color: u32) {
    if y < top || y >= top + 14 {
        return;
    }
    let line = y - top;
    for (i, &code) in s.iter().take(64).enumerate() {
        let mut b = glyph_row(code, line);
        let mut px = x + i * 8;
        let bg = if top < 34 { TITLE } else { BASE };
        let q = (color & 0xfcfcfc) >> 2;
        let v = (bg & 0xfcfcfc) >> 2;
        while b != 0 {
            let ink = match b & 3 {
                1 => q + 3 * v,
                2 => 3 * q + v,
                3 => color,
                _ => bg,
            };
            span(px, px + 1, ink);
            px += 1;
            b >>= 2;
        }
    }
}
fn result(code: u8) -> (&'static [u8], u32) {
    match code {
        1 => (b"Bloqueado: sin autorizacion", RED),
        2 => (b"Permiso local. Pendiente relay remoto", GOLD),
        3 => (b"Red QEMU: sin NIC / salida cerrada", MUTED),
        4 => (b"Solo youtube: resto denegado", CYAN),
        5 => (b"Relay no validado / TLS no verificado", GOLD),
        6 => (b"Denegado: comando o sitio no exacto", RED),
        _ => (b"redz red / permisos / verificar / revocar", MUTED),
    }
}
#[inline(never)]
fn draw(field: &Field, h: &History, rx: u64, focus: bool, status: u8, rows: (usize, usize)) {
    for y in rows.0..rows.1 {
        span(0, 800, BASE);
        rect(y, 0, 34, 0, 800, TITLE);
        rect(y, 0, 34, 0, 3, CYAN);
        text(y, 10, 28, b">_ BMO", MUTED);
        text(y, 10, 368, b"Terminal", INK);
        rect(y, 13, 21, 604, 612, if status == 2 { GOLD } else { RED });
        text(y, 10, 624, b"Ring 3 / REDZ", MUTED);
        rect(y, 34, 35, 0, 800, RULE);
        text(y, 56, 28, b"BMO-X2  /  PC SOBERANO", CYAN);
        text(y, 78, 28, b"Consola local  /  REDZ", MUTED);
        text(y, 99, 28, b"https://www.youtube.com:443", INK);
        let (s, c) = result(status);
        text(y, 120, 28, s, c);
        for (i, l) in h.lines.iter().take(usize::from(h.len)).enumerate() {
            let top = 160 + i * 70;
            text(y, top, 28, b"bmo@pc-soberano", GREEN);
            text(y, top, 156, b"~", VIOLET);
            text(y, top + 20, 28, b"$", CYAN);
            text(
                y,
                top + 20,
                46,
                l.cells.get(..usize::from(l.len)).unwrap_or(&[]),
                INK,
            );
            let (s, c) = result(l.result);
            rect(y, top + 4, top + 10, 16, 20, c);
            text(y, top + 37, 46, s, c);
            rect(y, top + 60, top + 61, 28, 772, RULE);
        }
        let top = 160 + usize::from(h.len) * 70;
        rect(y, top, top + 35, 17, 19, if focus { CYAN } else { RULE });
        text(y, top, 28, b"bmo@pc-soberano", GREEN);
        text(y, top, 156, b"~", VIOLET);
        text(y, top + 20, 28, b"$", CYAN);
        if (top + 20..top + 34).contains(&y) {
            for (i, v) in field
                .cells
                .iter()
                .copied()
                .take(usize::from(field.len))
                .enumerate()
            {
                text(
                    y,
                    top + 20,
                    46 + i * 8,
                    &[u8::try_from(v).unwrap_or(b'?')],
                    INK,
                );
            }
        }
        if focus && (top + 20..top + 34).contains(&y) {
            let x = 46 + usize::from(field.at) * 8;
            span(x, x + 2, CYAN);
        }
        if focus && y == top + 35 {
            let (a, b) = field.range();
            span(46 + usize::from(a) * 8, 46 + usize::from(b) * 8, VIOLET);
        }
        rect(y, 574, 575, 0, 800, RULE);
        text(
            y,
            583,
            28,
            b"F4 foco | Ctrl+A seleccionar | Enter ejecutar",
            MUTED,
        );
        text(y, 583, 576, b"QEMU / SIN INTERNET", MUTED);
        expect(request(rx + 4, 8, y as u64, 1), 0);
    }
}
fn parse_cells(cells: &[u16]) -> Result<Command, CommandError> {
    let mut bytes = [0u8; SIZE];
    if cells.len() > SIZE {
        return Err(CommandError::Syntax);
    }
    for (src, dst) in cells.iter().zip(bytes.iter_mut()) {
        if *src > 127 {
            return Err(CommandError::Syntax);
        }
        *dst = *src as u8;
    }
    commands::parse(bytes.get(..cells.len()).ok_or(CommandError::Syntax)?)
}
#[inline(never)]
fn terminal_key(word: u64, focused: bool, mods: &mut u8, f: &mut Field) -> (bool, bool) {
    if !focused || word >> 16 != 1 {
        return (false, false);
    }
    let k = word as u8;
    let down = word & 256 != 0;
    let mask = match k {
        0xe0 | 0xe4 => 1,
        0xe1 | 0xe5 => 2,
        _ => 0,
    };
    if mask != 0 {
        if down {
            *mods |= mask;
        } else {
            *mods &= !mask;
        }
        return (false, false);
    }
    if !down {
        return (false, false);
    }
    if k == 0x28 {
        return (false, true);
    }
    let ctrl = *mods & 1 != 0;
    let shift = *mods & 2 != 0;
    let edit = match k {
        0x04 if ctrl => Some(Edit::SelectAll),
        0x2a => Some(Edit::Backspace),
        0x4c => Some(Edit::Delete),
        0x4f => Some(Edit::Right),
        0x50 => Some(Edit::Left),
        0x4a => Some(Edit::Home),
        0x4d => Some(Edit::End),
        _ => None,
    };
    if let Some(key) = edit {
        f.event(TextEvent::Edit { key, extend: shift });
        return (true, false);
    }
    if ctrl {
        return (false, false);
    }
    let ch = match k {
        4..=29 => {
            if shift {
                b'A' + k - 4
            } else {
                b'a' + k - 4
            }
        }
        30..=38 => b'1' + k - 30,
        39 => b'0',
        44 => b' ',
        45 => b'-',
        46 => b'=',
        55 => b'.',
        56 => b'/',
        _ => return (false, false),
    };
    f.event(TextEvent::Insert(char::from(ch)));
    (true, false)
}
#[inline(never)]
#[unsafe(export_name = "app_worker")]
pub extern "C" fn unused_worker() -> ! {
    stop()
}
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(reply: u64) -> ! {
    if reply != 0 {
        unused_worker();
    }
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else {
        0x10005
    };
    let mut modifiers = 0u8;
    let mut field = Field {
        cells: [0; SIZE],
        len: 0,
        at: 0,
        anchor: 0,
    };
    let mut h = History::new();
    let (mut approved, mut epoch) = (false, 1u64);
    let (mut count, mut commands, mut errors, mut focused) = (0u64, 0u64, 0u64, false);
    let mut status = 1u8;
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                let old = focused;
                match word {
                    0x1013d => focused = true,
                    0x10003 | 0x20003 | 0x40000 | 0x10129 | 0x101e3 | 0x101e7 => focused = false,
                    _ => {}
                }
                if !focused {
                    modifiers = 0;
                }
                let (edit, enter) = terminal_key(word, focused, &mut modifiers, &mut field);
                if enter && field.len > 0 {
                    let cells = field.cells.get(..usize::from(field.len)).unwrap_or(&[]);
                    let mut code = 7;
                    if cells == [108, 105, 109, 112, 105, 97, 114] {
                        h = History::new();
                    } else {
                        if cells != [97, 121, 117, 100, 97] {
                            match parse_cells(cells).and_then(|c| {
                                commands::apply(1, Origin::Owner(1), approved, epoch, c)
                                    .map(|(next, e)| (next, e, c))
                            }) {
                                Ok((next, next_epoch, command)) => {
                                    approved = next;
                                    epoch = next_epoch;
                                    status = if approved { 2 } else { 1 };
                                    code = match command {
                                        Command::Network => 3,
                                        Command::Permissions => 4,
                                        Command::Verify => 5,
                                        _ => status,
                                    };
                                }
                                Err(_) => {
                                    code = 6;
                                    errors += 1;
                                }
                            }
                        }
                        h.put(&field, code);
                    }
                    commands += 1;
                    field.len = 0;
                    field.at = 0;
                    field.anchor = 0;
                    draw(&field, &h, rx, focused, status, (0, 418));
                } else if word == 0x10003 || word == 0x20003 {
                    draw(&field, &h, rx, focused, status, (0, 600));
                } else if old != focused {
                    draw(&field, &h, rx, focused, status, (0, 418));
                } else if edit {
                    draw(
                        &field,
                        &h,
                        rx,
                        focused,
                        status,
                        (180 + usize::from(h.len) * 70, 196 + usize::from(h.len) * 70),
                    );
                }
                count += 1;
                note(2, word);
                note(
                    3,
                    u64::from(field.len)
                        | (u64::from(field.at) << 8)
                        | (u64::from(focused) << 16)
                        | (u64::from(field.anchor) << 24),
                );
                note(4, commands);
                note(5, status as u64);
                note(6, epoch);
                note(7, errors);
                note(0, count);
            }
            Reply(-5, 0) | Reply(-6, 0) => {}
            Reply(-2, 0) if rx == 0x10005 => {
                focused = false;
                modifiers = 0;
                rx = 0x20005;
            }
            _ => stop(),
        }
    }
}
