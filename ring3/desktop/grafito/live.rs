//! Existing BMO scanline IPC, native Grafito-inspired shell in CPL3.
#![no_std]
#[path = "../../input/call.rs"]
#[allow(dead_code)]
mod call;
mod scene;
mod state;
mod theme;
use call::{Reply, request};
use scene::Canvas;
use state::Desk;
fn stop() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
#[unsafe(export_name = "app_worker")]
#[inline(never)]
pub extern "C" fn worker() -> ! {
    stop()
}
fn note(i: usize, v: u64) {
    unsafe { (0x402000 as *mut u64).add(i).write_volatile(v) }
}
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(reply: u64) -> ! {
    if reply != 0 {
        worker();
    }
    let mut desk = Desk::new();
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else {
        0x10005
    };
    let (mut count, mut frame) = (0u64, 0u64);
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                let old = desk;
                if desk.input(word) {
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
                    for y in lo..hi {
                        let line = unsafe { &mut *(0x402040 as *mut [u32; 800]) };
                        Canvas { line, y: y as i32 }.draw(&desk);
                        if request(rx + 4, 8, y as u64, 1).0 != 0 {
                            stop();
                        }
                    }
                    frame += 1;
                    note(4, (hi - lo) as u64);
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
            }
            _ => stop(),
        }
    }
}
