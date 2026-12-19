//! Fixture QEMU. Escala un prestamo privado sin tocar MMIO.
#![no_std]
use core::arch::{asm, naked_asm};

const FRAME: *mut u32 = 0x420000 as *mut u32;
const TAG: u32 = 0x46524d31;

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { asm!("ud2", options(noreturn)) }
}

// Identico punto de salida y marco vacio que el perfil display.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    naked_asm!(
        "push rdi", "push rdx",
        "mov rdi, rsi", "mov rsi, rdx", "mov rdx, rcx",
        "call {render}",
        "pop rsi", "pop rdi", "mov edx, eax",
        "mov eax, 1", "syscall", "ud2",
        render = sym render,
    )
}

extern "C" fn render(step: usize, operation: u64, _: i32) -> u32 {
    if (operation == 6 || operation == 7) && step < 475 {
        // La semilla inicial no debe cambiar en los turnos de bloque.
        return 0;
    }
    if operation != 8 || step >= 64 {
        return 1;
    }
    if step != 0 {
        return 0;
    }
    // El mapeo EXPOSE presta exactamente 800*600 XRGB. La semilla ocupa
    // 640*400 palabras y un marcador. El destino (y*800+x) nunca es
    // menor que la fuente, por lo que recorrer al reves evita solapamiento.
    unsafe {
        if FRAME.add(640*400).read() != TAG {
            return 1;
        }
        for y in (0..600).rev() {
            for x in (0..800).rev() {
                let src = (y*400/600)*640 + x*640/800;
                FRAME.add(y*800+x).write(FRAME.add(src).read() & 0x00ffffff);
            }
        }
    }
    0
}
