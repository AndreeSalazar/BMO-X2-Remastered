//! Segundo servicio. Una pagina anulada, sin puertos ni permiso DMA.
#![no_std]
#[allow(dead_code)]
#[path="../../ring3/input/call.rs"]
mod call;
use call::request;

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(handle:u64)->! {
    let page=0x404000 as *mut u64;
    let mut bad=0;
    for i in 0..512 {
        bad|=unsafe { page.add(i).read_volatile() };
    }
    if bad!=0 || request(0x10003,0,0,0).0!=-2 { fail() }
    let sentinel=0x4c4f414e5f424d4f;
    unsafe { page.add(511).write_volatile(sentinel); }
    request(handle,3,sentinel,1);
    fail()
}

fn fail()->! { unsafe { core::arch::asm!("ud2",options(noreturn)); } }
