//! Cliente CPL3 del banco AC97. No recibe puertos ni punteros DMA.
#![no_std]
#[allow(dead_code)]
#[path="../../ring3/input/call.rs"]
mod call;
use call::{Reply,request};

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(handle:u64, _cancel:u64)->! {
    #[cfg(page_handoff)]
    {
        let mut sum=0u64;
        for i in 0..512 {
            let word=unsafe { core::ptr::read_volatile((0x404000 + i*8) as *const u64) };
            sum=sum.wrapping_add(word);
        }
        if request(handle,5,sum,1).0 != 0 { fail(); }
    }
    // Un handle antiguo no puede consumir el recibo actual.
    if request(handle-1,0,0,0).0 != -2 { fail(); }
    #[cfg(reuse_session)]
    recover(handle);
    #[cfg(not(reuse_session))]
    {
    let Reply(code,detail)=if _cancel==1 {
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
}

#[cfg(reuse_session)]
fn recover(first:u64)->! {
    let Reply(code,detail)=request(first,0,0,0);
    if (code,detail)!=(-4,2) { fail() }
    // El supervisor suspende esta continuacion y la reanuda con el
    // nuevo permiso solo tras confirmar que el motor se detuvo.
    let Reply(next,detail)=request(first,3,2,1);
    if (next,detail)!=((first+1) as i64,0) { fail() }
    if request(first,0,0,0).0!=-2 { fail() }
    let fresh=next as u64;
    if !matches!(request(fresh,0,0,0),Reply(0,1)) { fail() }
    request(fresh,3,1,1);
    fail()
}

fn fail()->! { unsafe { core::arch::asm!("ud2",options(noreturn)); } }
