//! Two genuine independent CPL3 clients, one bounded loan and cached pixels.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[allow(dead_code)]
mod scene;
#[allow(dead_code)]
mod state;
mod surface_cache;
mod surface_protocol;
mod surface_worker;
#[allow(dead_code)]
mod theme;
mod window_render;
mod windows;

use call::{Reply, expect, request};
use scene::Canvas;
use surface_cache::{CACHE, clear, refresh};
use surface_worker::worker;
use window_render::paint;
use windows::{Action, H, Manager};

fn stop() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
fn note(i: usize, v: u64) {
    unsafe { (0x402000 as *mut u64).add(i).write_volatile(v) }
}

#[inline(never)]
fn remove(m: &mut Manager, i: usize) {
    m.closed(i);
    clear(i);
}

#[inline(never)]
fn refresh_window(m: &mut Manager, i: usize) {
    let Some(w) = m.windows.get_mut(i) else {
        stop()
    };
    m.error = refresh(i, w);
    if m.error != 0 {
        let _ = request(u64::from(w.token), 2, 0, 1);
        remove(m, i);
    }
}
#[inline(never)]
fn action(m: &mut Manager, a: Action, rx: u64) -> bool {
    match a {
        Action::None => return false,
        Action::Paint | Action::Layout => {}
        Action::Open(slot) => {
            let i = usize::from(slot);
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
                    if id == u64::from(w.previous) {
                        stop()
                    }
                    expect(request(u64::from(w.previous), 1, 1, 1), -2);
                }
                let Ok(id) = u32::try_from(id) else { stop() };
                w.token = id;
                w.minimized = false;
                refresh_window(m, i);
            } else if w.minimized {
                w.minimized = false;
                m.motion = if m.reduced { 0 } else { 6 + i as u8 };
            }
        }
        Action::Update(slot) => {
            let i = usize::from(slot);
            let Some(w) = m.windows.get_mut(i) else {
                stop()
            };
            if w.seq < 255 {
                refresh_window(m, i);
            }
        }
        // Test-only admission: deliberate invalid command to one worker.
        Action::TestFault(slot) => {
            let i = usize::from(slot);
            let Some(w) = m.windows.get(i) else { stop() };
            let id = u64::from(w.token);
            expect(request(id, 1, 0xffff, 1), -6);
            expect(request(id, 1, 2, 1), -2);
            remove(m, i);
            m.error = 0x406;
        }
        Action::Close(slot) => {
            let i = usize::from(slot);
            let Some(w) = m.windows.get(i) else { stop() };
            let old = u64::from(w.token);
            expect(request(old, 2, 0, 1), 0);
            expect(request(old, 1, 2, 1), -2);
            remove(m, i);
        }
    }
    true
}

#[inline(never)]
fn repaint(m: &Manager, rx: u64, lo: i32, hi: i32) {
    for y in lo..hi {
        let line = unsafe { &mut *(0x402040 as *mut [u32; 800]) };
        paint(&mut Canvas { line, y }, m, unsafe { &*CACHE });
        expect(request(rx + 4, 8, y as u64, 1), 0);
    }
    note(4, (hi - lo) as u64);
}
#[inline(never)]
fn stamp(m: &Manager, frame: u64) {
    note(
        2,
        (frame << 32)
            | u64::from(m.pulse) << 8
            | u64::from(m.reduced) << 16
            | u64::from(m.windows[0].minimized) << 17
            | u64::from(m.windows[1].minimized) << 18
            | u64::from(m.windows[0].maximized) << 19
            | u64::from(m.windows[1].maximized) << 20
            | u64::from(m.motion) << 24
            | m.focus as u64,
    );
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
                let old_focus = m.focus;
                let old_motion = m.motion;
                let old_y = m.windows.get(m.focus).map_or(48, |w| w.y);
                let a = m.input(word);
                if action(&mut m, a, rx) {
                    let (mut lo, mut hi) = (0, 600);
                    if word >> 16 == 3 {
                        lo = old.1.min(m.y) - 13;
                        hi = (old.1.max(m.y) + 20).min(600);
                        if m.dragging() {
                            let new_y = m.windows.get(m.focus).map_or(48, |w| w.y);
                            lo = lo.min(old_y.min(new_y) - 4);
                            hi = hi.max(old_y.max(new_y) + H + 10);
                        }
                        lo = lo.max(0);
                        hi = hi.min(600);
                    }
                    if word == 0x20000
                        || (word == 0x20100
                            && a == Action::Paint
                            && m.focus == old_focus
                            && m.motion == old_motion)
                    {
                        lo = (m.y - 13).max(0);
                        hi = (m.y + 20).min(600);
                    }
                    repaint(&m, rx, lo, hi);
                    frame += 1;
                }
                stamp(&m, frame);
                note(3, m.x as u64 | ((m.y as u64) << 16));
                note(5, u64::from(m.windows[0].token));
                note(6, u64::from(m.windows[1].token));
                note(
                    7,
                    u64::from(m.windows[0].seq) | u64::from(m.windows[1].seq) << 8 | m.error << 32,
                );
                count += 1;
                note(0, count);
            }
            Reply(-5, 0) if m.pulse >= 2 || m.motion != 0 => {
                let (mut lo, mut hi) = ((m.y - 13).max(0), (m.y + 20).min(600));
                if m.pulse >= 2 {
                    m.pulse = if m.pulse == 2 { 3 } else { 0 };
                }
                if m.motion != 0 {
                    let Some(w) = m.windows.get(usize::from(m.motion & 1)) else {
                        stop()
                    };
                    lo = lo.min(w.y - 4);
                    hi = hi.max(578);
                    m.motion = if m.motion & 2 != 0 { m.motion + 2 } else { 0 };
                }
                repaint(&m, rx, lo, hi);
                frame += 1;
                stamp(&m, frame);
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
