//! Cliente del banco: cada arranque muestra un punto de la secuencia A/B/C.
#![no_std]

use core::{arch::{asm,naked_asm}, slice};
mod present_contract;
use present_contract::{Grant, Reject, Surface};

const SRC: usize=640*400;
const DST: usize=800*600;
const GRANT: Grant=Grant { surface: 1, generation: 2 };

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { asm!("ud2", options(noreturn)) }
}

#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    naked_asm!(
        "push rdi", "push rdx", "mov rdi, rsi", "mov rsi, rdx", "mov rdx, rcx",
        "call {render}", "pop rsi", "pop rdi", "mov edx, eax", "mov eax, 1", "syscall", "ud2",
        render=sym render,
    )
}

extern "C" fn render(step: usize, op: usize, _: usize) -> u32 {
    if (op==6 || op==7) && step<475 { return 0; }
    if op!=8 || step>=64 { return 1; }
    if step!=0 { return 0; }
    // El banco mapea el origen R/NX y la salida exclusiva RW/NX, sin solape.
    let asset=unsafe { slice::from_raw_parts(0x800000 as *const u32,1+2*SRC) };
    let out=unsafe { slice::from_raw_parts_mut(0x420000 as *mut u32,DST) };
    let stage=asset[0];
    let a=&asset[1..=SRC];
    let c=&asset[1+SRC..];
    let Ok(mut surface)=Surface::new(GRANT,out,(800,600)) else { return 1; };
    if stage>2 { return 1; }
    let Ok(first)=surface.present(GRANT,1,a,(640,400)) else { return 1; };
    if first.sequence!=1 || first.generation!=2 { return 1; }
    if stage==0 { return 0; }
    surface.set_busy(true);
    if surface.present(GRANT,2,c,(640,400))!=Err(Reject::Busy) { return 1; }
    surface.set_busy(false);
    let stale=Grant { surface:1, generation:1 };
    if surface.present(stale,2,c,(640,400))!=Err(Reject::Denied)
        || surface.present(GRANT,2,c,(639,400))!=Err(Reject::Layout) {
        return 1;
    }
    // Comprobar todo A en la memoria de composicion ANTES de C.
    for (i,pixel) in surface.composed().iter().enumerate() {
        let src=((i/800)*400/600)*640+(i%800)*640/800;
        if *pixel!=a[src]&0x00ff_ffff { return 1; }
    }
    if stage==1 { return 0; }
    let Ok(last)=surface.present(GRANT,3,c,(640,400)) else { return 1; };
    if last.generation!=2 || last.sequence!=3
        || surface.present(GRANT,2,a,(640,400))!=Err(Reject::Sequence) {
        return 1;
    }
    0
}
