#![no_std]
#[allow(dead_code)]
#[path = "../input/call.rs"]
mod call;
use call::{expect, request};

// Dos instancias del mismo binario. Una palabra por sentido y sesion.
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(channel: u64, finish: u64) -> ! {
    let other = channel ^ 6;
    let value = channel ^ 0x5a5a;
    let marker = 0x402000 as *mut u64;
    // Esta palabra pertenece a la pila privada de la instancia.
    unsafe {
        if marker.read_volatile() != 0 { fail() }
        marker.write_volatile(value);
    }
    expect(request(0, 1, 0, 1), -2);
    expect(request(other, 1, 0, 1), -2);
    expect(request(channel | (1 << 32), 1, 0, 1), -2);
    expect(request(channel, 1, 0, 0x100000001), -1);
    expect(request(channel, 4, 0, 1), -3);
    expect(request(channel, 0, 1, 0), -3);
    expect(request(channel, 1, value, 1), 0);
    expect(request(channel, 1, value, 1), -2);
    for _ in 0..8192 {
        // Trabajo acotado con un testigo SSE que debe sobrevivir a la IRQ.
        let saved: u64;
        unsafe {
            core::arch::asm!(
                "movq xmm15, r10", "2:", "pause", "dec ecx", "jnz 2b", "movq rax, xmm15",
                in("r10") value, inout("ecx") 128u32 => _, out("rax") saved,
                out("xmm15") _, options(nostack, nomem)
            );
        }
        if saved != value { fail() }
        let ready = request(channel, 0, 0, 0);
        if ready.0 == -4 && ready.1 == 0 { continue }
        if ready.0 == -2 && ready.1 == 0 {
            // El otro extremo cayo. Solo queda el derecho a finalizar.
            expect(request(channel, 0, 0, 0), -2);
            request(finish, 3, value, 1);
            fail()
        }
        if ready.0 != 0 || ready.1 != 1 { fail() }
        let reply = request(channel, 2, 0, 1);
        if reply.0 != 0 || reply.1 != other ^ 0x5a5a { fail() }
        expect(request(channel, 0, 0, 0), -2);
        if unsafe { marker.read_volatile() } != value { fail() }
        request(finish, 3, reply.1.rotate_left(7) ^ value, 1);
        break;
    }
    fail()
}

fn fail() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
