//! Fixture QEMU. Escala un prestamo privado sin tocar MMIO.
#![no_std]
use core::arch::{asm, naked_asm};

const FRAME: *mut u32 = 0x420000 as *mut u32;
const TAG: u32 = 0x46524d31;

#[cfg(band_probe)]
#[allow(dead_code)]
mod frame_bands;
#[cfg(band_probe)]
const BAND_COUNT: usize = match option_env!("BMO_BAND_COUNT") {
    Some(value) => match value.as_bytes() {
        b"1" => 1, b"5" => 5, b"10" => 10, b"11" => 11,
        _ => panic!("invalid band count"),
    },
    None => panic!("missing band count"),
};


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
    #[cfg(band_probe)]
    return render_steps(step);
    #[cfg(not(band_probe))]
    scale_original(step)
}

#[cfg(not(band_probe))]
fn scale_original(step: usize) -> u32 {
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

// Las bandas se recorren de abajo arriba dentro de la concesion actual.
// No hay paralelismo en este perfil ni dos escritores del marco.
#[cfg(band_probe)]
fn render_steps(step: usize) -> u32 {
    use frame_bands::{HEIGHT, SRC_H, SRC_W, WIDTH, render_row};
    if step >= BAND_COUNT {
        return 0;
    }
    unsafe {
        if step == 0 && FRAME.add(SRC_W * SRC_H).read() != TAG {
            return 1;
        }
        let band = BAND_COUNT - 1 - step;
        let first = band * HEIGHT / BAND_COUNT;
        let end = (band + 1) * HEIGHT / BAND_COUNT;
        for y in (first..end).rev() {
            if y == 0 {
                // Excepcion: la primera fila se solapa con su origen.
                for x in (0..WIDTH).rev() {
                    FRAME.add(x).write(FRAME.add(x * SRC_W / WIDTH).read() & 0x00ff_ffff);
                }
            } else {
                let src = y * SRC_H / HEIGHT * SRC_W;
                let dst = y * WIDTH;
                // Para y>=1: src+640 <= dst. El recorrido inverso
                // conserva el origen de las filas que faltan.
                render_row(&*FRAME.add(src).cast::<[u32; SRC_W]>(),
                           &mut *FRAME.add(dst).cast::<[u32; WIDTH]>());
            }
        }
    }
    0
}
