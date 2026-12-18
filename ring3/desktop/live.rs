//! Lector y compositor Q35. Un unico escritor, una linea por prestamo.
#![no_std]
#[path = "../input/call.rs"]
#[allow(dead_code)]
mod call;
mod compositor;
use call::{request, expect, Reply};
use compositor::{Canvas, spaces::Spaces};

// Los primeros 64 B son metadatos de sesion y testigos privados de QMP.
fn note(offset: usize, value: u64) {
    unsafe { (0x402000 as *mut u64).add(offset).write_volatile(value) }
}

fn paint(view: &Spaces, token: u64, generation: u64) {
    for y in 0..600 {
        // Exclusivo del compositor. Sin referencia mutable al cruzar SYSCALL.
        let line = unsafe { &mut *(0x402040 as *mut [u32; 800]) };
        Canvas { line, y }.draw(view);
        expect(request(token, 8, y as u64, 1), 0);
    }
    note(2, (generation << 32) | ((view.panel as u64) << 8) | view.page as u64);
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    let mut view = Spaces::default();
    let mut frame = 0u64;
    let mut count = 0u64;
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else { 0x10005 };
    loop {
        match request(rx, 1, 0, 0) {
            Reply(0, word) => {
                if word == 0x10003 || word == 0x20003 {
                    view.release();
                    // Verificar caducidad, operacion y limites antes de pintar.
                    expect(request((rx + 4) ^ 0x30000, 8, 0, 1), -2);
                    expect(request(rx + 4, 8, 0, 0), -3);
                    expect(request(rx + 4, 7, 0, 1), -3);
                    expect(request(rx + 4, 8, 600, 1), -3);
                    expect(request(rx + 4, 8, 1 << 32, 1), -3);
                } else if !view.input(word) {
                    count += 1;
                    note(0, count);
                    continue;
                }
                frame += 1;
                paint(&view, rx + 4, frame);
                count += 1;
                note(0, count);
            }
            Reply(-5 | -6, 0) => {}
            Reply(-2, 0) if rx == 0x10005 => {
                view.release();
                rx = 0x20005;
            }
            _ => unsafe { core::arch::asm!("ud2", options(noreturn)) },
        }
    }
}
