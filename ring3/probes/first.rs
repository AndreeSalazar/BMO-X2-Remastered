#![no_std]

// Sonda independiente, sin retorno. Las escrituras caen en la pila
// propia. El ultimo acceso debe entrar por #PF con U/S=1 y P=1.
#[unsafe(no_mangle)]
#[unsafe(link_section = ".client")]
pub extern "C" fn client_entry() -> ! {
    // La pagina privada de pila reserva 16 bytes por respuesta del banco.
    macro_rules! probe {
        ($index:expr, $call:expr, $handle:expr, $op:expr) => {
            unsafe {
                core::arch::asm!(
                    "syscall",
                    "mov [{slot}], rax",
                    "mov [{slot} + 8], rdx",
                    slot = const 0x402100 + $index * 16,
                    inlateout("rax") $call as u64 => _,
                    in("rdi") $handle as u64,
                    in("rsi") $op as u64,
                    inlateout("rdx") 0_u64 => _,
                    lateout("rcx") _, lateout("r11") _,
                );
            }
        };
    }
    const EVENT: u64 = 0x10001;
    probe!(0, 0, EVENT, 0);
    probe!(1, 1, 0, 1);
    probe!(2, 0x1_0000_0001_u64, EVENT, 1);
    probe!(3, 1, EVENT, 3);
    probe!(4, 1, EVENT, 1);
    probe!(5, 0, EVENT, 0);
    probe!(6, 1, EVENT, 2);
    probe!(7, 0, EVENT, 0);
    // El segundo evento tiene derechos distintos en cada contexto.
    const RECEIVE: u64 = 0x10002;
    const SEND: u64 = 0x20002;
    probe!(8, 0, RECEIVE, 4096);
    probe!(9, 0, RECEIVE, 1_000_000_001);
    probe!(10, 0, RECEIVE, 1_000_000_000);
    probe!(11, 1, SEND, 1);
    probe!(12, 0, SEND, 0);
    let selector: u16;
    unsafe {
        core::arch::asm!("mov {0:x}, cs", out(reg) selector, options(nomem, nostack));
        let witness = (u64::from(selector) << 32) | 0x424d4f32;
        core::arch::asm!(
            "mov [rsp - 8], {0}",
            "mov rax, [0xffffffff80000000]",
            "ud2",
            in(reg) witness,
            options(noreturn)
        );
    }
}
