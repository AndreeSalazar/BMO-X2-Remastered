//! Dos turnos efimeros. Una sola pagina externa y un cuadro privado del receptor.
#![no_std]
use desktop::{Desktop, BLOCK, BLOCKS, HEIGHT, WIDTH};
use core::arch::{asm, naked_asm};

const TILE: usize = 0x410000;
const FRAME: usize = 0x420000;

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { asm!("ud2", options(noreturn)) }
}

// RDI = concesion, RSI = indice, RDX = operacion, RCX = desplazamiento.
// RSP inicial alineado a 16. La puerta es terminal para este turno.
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

extern "C" fn render(index: usize, operation: u64, scroll: i32) -> u32 {
    if index >= BLOCKS || !(0..=1600).contains(&scroll) {
        return 1;
    }
    match operation {
        6 => {
            let mut desktop = Desktop::default();
            desktop.scroll_by(scroll);
            // Solo el productor recibe RW NX para esta pagina durante el turno.
            let page = unsafe { &mut *(TILE as *mut [u32; BLOCK * BLOCK]) };
            desktop.render_block(index, page).is_err() as u32
        }
        7 => {
            // El prestamo anterior ya expiro. Ambas regiones son disjuntas.
            let page = unsafe { &*(TILE as *const [u32; BLOCK * BLOCK]) };
            let frame = unsafe { &mut *(FRAME as *mut [u32; WIDTH * HEIGHT]) };
            let x = index % (WIDTH / BLOCK) * BLOCK;
            let y = index / (WIDTH / BLOCK) * BLOCK;
            let rows = BLOCK.min(HEIGHT - y);
            for j in 0..rows {
                let offset = (y + j) * WIDTH + x;
                frame[offset..offset+BLOCK].copy_from_slice(&page[j*BLOCK..(j+1)*BLOCK]);
            }
            page[rows * BLOCK..].iter().any(|&p| p != 0) as u32
        }
        _ => 1,
    }
}
