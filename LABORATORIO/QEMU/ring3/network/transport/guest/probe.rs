#![no_std]
use bmo_red_transport::lab;
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>)->! {loop{core::hint::spin_loop();}}
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode:u64)->u64{
    let (drop,deny)=match mode{1=>(false,false),2=>(true,false),3=>(false,true),_=>return 0xdead};
    let Some(w)=lab::exchange(drop,deny) else{return 0xdead;};
    0xa500_0000_0000_0000 | (u64::from(w.dropped)<<48) | (u64::from(w.fragments)<<32) |
        (u64::from(w.arp)<<24) | (u64::from(w.tcp)<<16) | u64::from(w.response_bytes)
}
