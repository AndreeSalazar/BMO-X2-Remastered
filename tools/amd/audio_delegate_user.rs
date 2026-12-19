//! Cliente CPL3 del banco AC97. No recibe puertos ni punteros DMA.
#![no_std]
#[allow(dead_code)]
#[path="../../ring3/input/call.rs"]
mod call;
use call::{Reply,request};

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(handle:u64, cancel:u64)->! {
    // Un handle antiguo no puede consumir el recibo actual.
    if request(handle-1,0,0,0).0 != -2 { fail(); }
    let Reply(code,detail)=if cancel==1 {
        request(handle,4,0,1)
    } else {
        request(handle,0,0,0)
    };
    let event=match (code,detail) {
        (0,1) => 1,
        (-4,2) => 2,
        (-6,3) => 3,
        _ => fail(),
    };
    request(handle,3,event,1);
    fail()
}

fn fail()->! { unsafe { core::arch::asm!("ud2",options(noreturn)); } }
