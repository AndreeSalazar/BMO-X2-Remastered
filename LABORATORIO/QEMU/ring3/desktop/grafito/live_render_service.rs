//! Experimental separate CPL3 raster service. Manager owns input and scanout.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
mod render_service_scene;
#[allow(dead_code)]
mod scene;
mod state;
mod theme;
use call::{Reply, expect, request};
use scene::Canvas;
use state::Desk;
fn stop() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
#[unsafe(export_name = "app_worker")]
#[inline(never)]
pub extern "C" fn worker(reply: u64, cmd: u64) -> ! {
    let y = (cmd & 1023) as i32;
    let desk = Desk {
        page: ((cmd >> 10) & 15) as u8,
        panel: ((cmd >> 14) & 3) as u8,
        style: ((cmd >> 16) & 3) as u8,
        x: ((cmd >> 18) & 1023) as i16,
        y: ((cmd >> 28) & 1023) as i16,
    };
    if y >= 600 || desk.page >= 9 || desk.x >= 800 || desk.y >= 600 || cmd >> 38 != 0 {
        stop()
    }
    let line = unsafe { &mut *(0x404000 as *mut [u32; 800]) };
    render_service_scene::draw(&mut Canvas { line, y }, &desk);
    let _ = request(reply, 1, cmd, 1);
    stop()
}
fn note(i: usize, v: u64) {
    unsafe { (0x402000 as *mut u64).add(i).write_volatile(v) }
}
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(reply: u64, cmd: u64) -> ! {
    if reply != 0 {
        worker(reply, cmd);
    }
    let mut desk = Desk::new();
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else {
        0x10005
    };
    let (mut count, mut frame) = (0u64, 0u64);
    let mut service = 0;
    let mut faults = 0;
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                let old = desk;
                // F7 is an explicit lab-only negative test. Revoke the renderer,
                // keep the coordinator and its state, then repaint with a new instance.
                let recover = word == 0x10140 && service != 0;
                if recover {
                    expect(request(service, 1, 1023, 1), -6);
                    expect(request(service, 1, 0, 1), -2);
                    service = 0;
                    faults += 1;
                }
                if desk.input(word) || recover {
                    let (mut lo, mut hi) = if word >> 16 == 3 {
                        (
                            old.y.min(desk.y) as usize,
                            (old.y.max(desk.y) as usize + 20).min(600),
                        )
                    } else {
                        (0, 600)
                    };
                    if word >> 16 == 3 {
                        if lo < 48 {
                            lo = 0;
                            hi = hi.max(48);
                        }
                        if hi > 515 {
                            lo = lo.min(515);
                            hi = hi.max(585);
                        }
                    }
                    if service == 0 {
                        let Reply(0, id) = request(rx + 43, 1, 0, 1) else {
                            stop()
                        };
                        service = id;
                    }
                    let base = u64::from(desk.page) << 10
                        | u64::from(desk.panel) << 14
                        | u64::from(desk.style) << 16
                        | (desk.x as u64) << 18
                        | (desk.y as u64) << 28;
                    for y in lo..hi {
                        let cmd = base | y as u64;
                        let Reply(0, receipt) = request(service, 1, cmd, 1) else {
                            stop()
                        };
                        if receipt != cmd {
                            stop()
                        }
                        // Renderer suspended; loan R/NX, copy before any new turn.
                        unsafe {
                            core::ptr::copy_nonoverlapping(
                                0x404000 as *const u32,
                                0x402040 as *mut u32,
                                800,
                            );
                        }
                        if request(rx + 4, 8, y as u64, 1).0 != 0 {
                            stop();
                        }
                    }
                    frame += 1;
                    note(4, (hi - lo) as u64);
                    note(5, service);
                    note(6, faults);
                }
                note(
                    2,
                    (frame << 32)
                        | u64::from(desk.style) << 16
                        | u64::from(desk.panel) << 8
                        | u64::from(desk.page),
                );
                note(3, desk.x as u64 | (desk.y as u64) << 16);
                count += 1;
                note(0, count);
            }
            Reply(-5 | -6, 0) => {}
            Reply(-2, 0) if rx == 0x10005 => {
                desk = Desk::new();
                rx = 0x20005;
                service = 0;
            }
            _ => stop(),
        }
    }
}
