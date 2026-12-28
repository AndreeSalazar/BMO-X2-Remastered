//! Two genuine independent CPL3 clients, one bounded loan and cached pixels.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[allow(dead_code)]
mod scene;
#[allow(dead_code)]
mod state;
#[allow(dead_code)]
mod theme;
mod windows;

use call::{Reply, expect, request};
use scene::Canvas;
use theme::*;
use windows::{Action, H, Manager, W, Window};

const LOAN: *mut u32 = 0x404000 as *mut u32;
const CACHE: *mut [[u32; 32]; 2] = 0x402cc0 as *mut [[u32; 32]; 2];

fn stop() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
fn note(i: usize, v: u64) {
    unsafe { (0x402000 as *mut u64).add(i).write_volatile(v) }
}

fn refresh(i: usize, w: &mut Window) -> u64 {
    let command = if w.seq == 0 { 1 } else { 2 };
    let Reply(status, seq) = request(w.token, 1, command, 1);
    if status != 0 {
        return 0x200 | ((0 - status) as u64 & 255);
    }
    if seq == 0 || seq > 255 || seq != u64::from(w.seq) + 1 {
        return 0x300 | (seq & 255);
    }
    // The worker has yielded; only its current R/NX loan is visible.
    for j in 0..32 {
        unsafe {
            let Some(dst) = (*CACHE).get_mut(i).and_then(|p| p.get_mut(j)) else {
                stop()
            };
            *dst = LOAN.add(j).read_volatile() & 0xffffff;
        }
    }
    w.seq = seq as u8;
    0
}

fn action(m: &mut Manager, a: Action, rx: u64) -> bool {
    match a {
        Action::None => return false,
        Action::Paint => {}
        Action::Open(i) => {
            m.focus = i;
            let Some(w) = m.windows.get_mut(i) else {
                stop()
            };
            if w.token == 0 {
                let Reply(status, id) = request(rx + 43 + i as u64, 1, 0, 1);
                if status != 0 {
                    m.error = 0x100 | ((0 - status) as u64 & 255);
                    return false;
                }
                if w.previous != 0 {
                    if id == w.previous {
                        stop()
                    }
                    expect(request(w.previous, 1, 1, 1), -2);
                }
                w.token = id;
                m.error = refresh(i, w);
                if m.error != 0 {
                    let _ = request(w.token, 2, 0, 1);
                    m.closed(i);
                }
            }
        }
        Action::Update(i) => {
            let Some(w) = m.windows.get_mut(i) else {
                stop()
            };
            if w.seq < 255 {
                m.error = refresh(i, w);
                if m.error != 0 {
                    let _ = request(w.token, 2, 0, 1);
                    m.closed(i);
                }
            }
        }
        // Test-only admission: deliberate invalid command to one worker.
        Action::TestFault(i) => {
            let Some(w) = m.windows.get(i) else { stop() };
            let id = w.token;
            expect(request(id, 1, 0xffff, 1), -6);
            expect(request(id, 1, 2, 1), -2);
            m.closed(i);
            m.error = 0x406;
            unsafe {
                let Some(p) = (*CACHE).get_mut(i) else { stop() };
                p.fill(0);
            }
        }
        Action::Close(i) => {
            let Some(w) = m.windows.get(i) else { stop() };
            let old = w.token;
            expect(request(old, 2, 0, 1), 0);
            expect(request(old, 1, 2, 1), -2);
            m.closed(i);
            unsafe {
                let Some(p) = (*CACHE).get_mut(i) else { stop() };
                p.fill(0);
            }
        }
    }
    true
}

fn paint(c: &mut Canvas<'_>, m: &Manager, pixels: &[[u32; 32]; 2]) {
    c.background();
    c.rect(0, 0, 800, 48, CHROME);
    c.rect(0, 47, 800, 1, RIM);
    c.diamond(25, 23, 10, CYAN);
    c.word(0, 46, 16, CHROME, INK);
    c.word(1, 136, 16, CHROME, MUTED);
    c.word(2, 305, 16, CHROME, MUTED);
    for i in 0..2 {
        let x = 500 + i as i32 * 140;
        c.capsule(
            x,
            8,
            132,
            32,
            if m.windows.get(i).is_some_and(|w| w.token != 0) {
                CARD
            } else {
                CHROME
            },
        );
        c.word(3 + i, x + 20, 16, CHROME, INK);
    }
    for i in [1 - m.focus, m.focus] {
        let Some(w) = m.windows.get(i) else { continue };
        if w.token == 0 {
            continue;
        }
        let (x, y) = (w.x, w.y);
        let active = i == m.focus;
        c.rounded(x - 5, y - 2, W + 10, H + 10, BG);
        c.rounded(x, y, W, H, if active { CYAN } else { RIM });
        c.rounded(x + 1, y + 1, W - 2, H - 2, CHROME);
        c.rect(x + 1, y + 42, W - 2, 1, RIM);
        c.rounded(x + 16, y + 15, 14, 14, CLOSE);
        c.word(5 + i, x + 116, y + 15, CHROME, INK);
        let yy = c.y - y - 55;
        if (0..152).contains(&yy) {
            for col in 0..8 {
                let color = pixels
                    .get(i)
                    .and_then(|p| p.get((yy / 38) as usize * 8 + col))
                    .copied()
                    .unwrap_or(BG);
                let j = x + 79 + col as i32 * 19;
                c.span(j, j + 19, color);
            }
        }
        c.word(7, x + 100, y + 217, CHROME, MUTED);
    }
    c.capsule(208, 536, 384, 42, CHROME);
    c.word(8, 228, 549, CHROME, INK);
    c.word(9, 395, 549, CHROME, MUTED);
    let dy = c.y - m.y;
    if (0..13).contains(&dy) {
        c.span(m.x, m.x + (dy / 2 + 2).min(8), BG);
        c.span(m.x + 1, m.x + (dy / 2 + 1).min(7), INK);
    }
}

#[unsafe(export_name = "app_worker")]
#[inline(never)]
pub extern "C" fn worker(reply: u64, cmd: u64) -> ! {
    let seq = 0x402000 as *mut u64;
    let old = unsafe { seq.read_volatile() };
    if cmd == 1 && old == 0 || cmd == 2 && (1..255).contains(&old) {
        let n = old + 1;
        let kind = reply & 15;
        for y in 0..4 {
            for x in 0..8 {
                let color = if kind == 0 {
                    (0x18 + n * 9 + x * 4) << 16 | (0x42 + y * 13) << 8 | (0x85 + x * 9)
                } else {
                    (0x5b + x * 13) << 16 | (0x32 + n * 7 + y * 3) << 8 | (0x90 + y * 10)
                };
                unsafe {
                    LOAN.add((y * 8 + x) as usize)
                        .write_volatile((color & 0xffffff) as u32);
                }
            }
        }
        unsafe {
            seq.write_volatile(n);
        }
        let _ = request(reply, 1, n, 1);
    }
    stop()
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(reply: u64, cmd: u64) -> ! {
    if reply != 0 {
        worker(reply, cmd)
    }
    let mut m = Manager::new();
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else {
        0x10005
    };
    let (mut count, mut frame) = (0, 0);
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                let old = (m.x, m.y);
                let old_windows = [
                    (m.windows[0].x, m.windows[0].y),
                    (m.windows[1].x, m.windows[1].y),
                ];
                let a = m.input(word);
                if action(&mut m, a, rx) {
                    let (mut lo, mut hi) = (0, 600);
                    if word >> 16 == 3 {
                        lo = old.1.min(m.y);
                        hi = (old.1.max(m.y) + 13).min(600);
                        for (before, after) in old_windows.iter().zip(m.windows.iter()) {
                            if *before != (after.x, after.y) {
                                lo = lo.min(before.1.min(after.y) - 4);
                                hi = hi.max(before.1.max(after.y) + H + 10);
                            }
                        }
                        lo = lo.max(0);
                        hi = hi.min(600);
                    }
                    for y in lo..hi {
                        let line = unsafe { &mut *(0x402040 as *mut [u32; 800]) };
                        paint(&mut Canvas { line, y }, &m, unsafe { &*CACHE });
                        expect(request(rx + 4, 8, y as u64, 1), 0);
                    }
                    frame += 1;
                    note(4, (hi - lo) as u64);
                }
                note(2, (frame << 32) | m.focus as u64);
                note(3, m.x as u64 | ((m.y as u64) << 16));
                note(5, m.windows[0].token);
                note(6, m.windows[1].token);
                note(
                    7,
                    u64::from(m.windows[0].seq) | u64::from(m.windows[1].seq) << 8 | m.error << 32,
                );
                count += 1;
                note(0, count);
            }
            Reply(-5 | -6, 0) => {}
            Reply(-2, 0) if rx == 0x10005 => {
                m = Manager::new();
                rx = 0x20005;
            }
            _ => stop(),
        }
    }
}
