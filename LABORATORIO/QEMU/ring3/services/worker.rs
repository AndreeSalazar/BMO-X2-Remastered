#![no_std]
#[allow(dead_code)]
#[path = "../input/call.rs"]
mod call;
use call::{request, expect};

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(token: u64, mut message: u64) -> ! {
    expect(request(0x10003, 1, 0, 1), -2);
    expect(request(token ^ 1, 1, 0, 1), -2);
    expect(request(token, 0, 0, 0), -2);
    expect(request(token, 2, 0, 1), -3);
    let mut seq = 0u64;
    // La pila es privada, el prestamo esta en 404000 con permiso de lectura.
    let stack = 0x402000 as *mut u64;
    let loan = 0x404000 as *const u64;
    unsafe {
        if stack.read_volatile() != 0 || loan.add(511).read_volatile() != !loan.read_volatile() {
            core::arch::asm!("ud2", options(noreturn));
        }
        stack.write_volatile(token);
    }
    loop {
        // Sondas de fallo sin referencias Rust a memoria fuera del dominio.
        unsafe {
            match u64::MAX - message {
                0 => core::arch::asm!("mov qword ptr [0x404000], 1", options(nostack)),
                1 => core::arch::asm!("mov rax, [0x405000]", out("rax") _, options(nostack)),
                2 => core::arch::asm!("mov rax, [0xffffffff80000000]", out("rax") _, options(nostack)),
                3 => core::arch::asm!("ud2", options(noreturn)),
                4 => loop { core::hint::spin_loop(); },
                _ => {}
            }
            if stack.read_volatile() != token {
                core::arch::asm!("ud2", options(noreturn));
            }
        }
        let value = message ^ unsafe { loan.read_volatile() } ^ (seq<<32);
        seq = seq.wrapping_add(1);
        // La puerta preserva R10 y FX al suspender al trabajador. Cambiar
        // el patron en cada ronda detecta una restauracion tardia o ajena.
        let tag = (token << 32) | seq;
        let (code, next, saved_tag, saved_fx): (i64, u64, u64, u64);
        unsafe {
            core::arch::asm!(
                "movq xmm15, r10",
                "call {gate}",
                "movq r8, xmm15",
                gate = sym request,
                in("rdi") token, in("rsi") 1u64, in("rcx") 1u64,
                inout("rdx") value => next, lateout("rax") code,
                inout("r10") tag => saved_tag, lateout("r8") saved_fx,
                clobber_abi("C"),
            );
        }
        if tag != saved_tag || tag != saved_fx {
            unsafe { core::arch::asm!("ud2", options(noreturn)) }
        }
        if code != 0 {
            unsafe { core::arch::asm!("ud2", options(noreturn)) }
        }
        message = next;
    }
}
