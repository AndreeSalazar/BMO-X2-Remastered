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
    // El perfil no genera SIMD fuera de esta sonda. El estado inicial
    // debe estar limpio y el resultado anterior distingue A (-3) de B (-2).
    unsafe {
        core::arch::asm!(
            "movq [0x402200], xmm0",
            "movq xmm0, [0x402190]",
            options(nostack)
        );
    }
    probe!(10, 0, RECEIVE, 1_000_000_000);
    probe!(11, 1, SEND, 1);
    probe!(12, 0, SEND, 0);
    unsafe {
        core::arch::asm!("movq [0x402208], xmm0", options(nostack));
    }
    probe!(13, 0, 0x20001, 0);
    probe!(14, 1, 0x20001, 1);
    probe!(15, 0, EVENT, 0);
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

// La sonda importa el mismo estado que las pruebas del driver en host.
#[allow(unused_attributes)]
#[path = "../drivers/usb-hid-boot/src/lib.rs"]
mod hid;

#[inline(never)]
fn record(event: hid::InputEvent, index: &mut usize) {
    use hid::InputEvent::*;
    let code = match event {
        Key { usage, down } => 0x10000 | ((down as u32) << 8) | usage as u32,
        Button { index, down } => 0x20000 | ((down as u32) << 8) | index as u32,
        Motion { dx, dy } => 0x30000 | ((dx as u8 as u32) << 8) | dy as u8 as u32,
    };
    if *index < 16 {
        // La pila privada reserva 64 bytes de captura para el banco.
        unsafe {
            core::arch::asm!("mov [0x402300 + {i} * 4], {code:e}",
                i = in(reg) *index, code = in(reg) code, options(nostack));
        }
        *index += 1;
    }
}

// B procesa informes sinteticos y luego deja de cooperar sin hacer SYSCALL.
#[unsafe(no_mangle)]
#[unsafe(link_section = ".spin")]
pub extern "C" fn stalled_sender() -> ! {
    let mut index = 0;
    for _ in 0..2 {
        let mut state = hid::InputState::default();
        let mut emit = |event| record(event, &mut index);
        let keys = core::hint::black_box([2, 0, 4, 4, 0, 0, 0, 0]);
        let mouse = core::hint::black_box([1, 255, 3]);
        let _ = state.keyboard(&keys, &mut emit);
        let _ = state.mouse(&mouse, &mut emit);
        state.disconnect_keyboard(&mut emit);
        let _ = state.mouse(&[1, 1, 0], &mut emit);
        state.disconnect_mouse(&mut emit);
    }
    loop {
        core::hint::spin_loop();
    }
}
