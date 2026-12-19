//! Variante de prueba de live. Mismo scanline e IPC que el escritorio normal.
#![no_std]
#[path="../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[path = "../render/compositor.rs"]
mod compositor;
#[allow(dead_code)]
#[path = "../surface/present_contract.rs"]
mod present_contract;

use call::{request, expect, Reply};
use compositor::{Canvas, spaces::Spaces};
use present_contract::{Grant, Reject, admit};

fn note(n: usize,value: u64) {
    unsafe { (0x402000 as *mut u64).add(n).write_volatile(value) }
}

fn paint(view: &Spaces,handle: u64,generation: u64) {
    for y in 0..600 {
        let line=unsafe { &mut *(0x402040 as *mut [u32;800]) };
        Canvas { line, y }.draw(view);
        expect(request(handle,8,y as u64,1),0);
    }
    note(4,600);
    note(2,generation<<32 | u64::from(view.seat().panel)<<8 | u64::from(view.page));
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start() -> ! {
    let mut view=Spaces::default();
    let mut count=0u64;
    let mut visual=0u64;
    let mut last=0u64;
    let mut rx=0x10005;
    let mut tried=false;
    loop {
        match request(rx,1,0,0) {
            Reply(0,word) => {
                let grant=Grant { surface:1, generation:(rx>>16) as u32 };
                if word==0x10003 || word==0x20003 {
                    view.release();
                    visual+=1;
                    paint(&view,rx+4,visual);
                    last=1;
                } else if word==0x1013f && last==1 && !tried {
                    // F6: forzar ocupado antes de emitir la primera fila.
                    if admit(grant,grant,2,last,true,true)!=Err(Reject::Busy) {
                        unsafe { core::arch::asm!("ud2",options(noreturn)) }
                    }
                    tried=true;
                    note(5,2);
                    note(6,0);
                } else if word==0x10140 && last==1 && tried {
                    // F7: se acepta C, se compone Cabina y solo se confirma
                    // cuando terminan los 600 INVOKE. No es un flip atomico.
                    if admit(grant,grant,3,last,true,false).is_err()
                        || !view.input(0x1013b) {
                        unsafe { core::arch::asm!("ud2",options(noreturn)) }
                    }
                    visual+=1;
                    paint(&view,rx+4,visual);
                    last=3;
                    note(5,3);
                    note(6,600);
                }
                count+=1;
                note(0,count);
            }
            Reply(-5 | -6,0) => {}
            Reply(-2,0) if rx==0x10005 => {
                view.release();
                rx=0x20005;
                last=0;
                tried=false;
            }
            _ => unsafe { core::arch::asm!("ud2",options(noreturn)) },
        }
    }
}
