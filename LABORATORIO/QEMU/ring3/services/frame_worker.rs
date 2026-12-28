//! Consumidor del banco: verifica las 250 paginas, no dispone de escritura.
#![no_std]
#[allow(dead_code)]
#[path="../input/call.rs"]
mod call;
use call::request;

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(reply:u64,sequence:u64) -> ! {
    let loan=0x404000 as *const u32;
    for i in 0..640*400 {
        if unsafe { loan.add(i).read_volatile() }!=((i as u32)^(sequence as u32*0x10203)).rotate_left(5) {
            unsafe { core::arch::asm!("ud2",options(noreturn)) }
        }
    }
    let _=request(reply,1,sequence,1);
    loop { unsafe { core::arch::asm!("ud2",options(noreturn)) } }
}
