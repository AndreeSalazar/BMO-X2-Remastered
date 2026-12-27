#![no_std]
use bmo_red_virtio::{pci, queue, negotiation};
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>)->! { loop { core::hint::spin_loop(); } }
static PCI: &[u8;256] = include_bytes!("../fixtures/q35.bin");
#[unsafe(no_mangle)]
pub extern "C" fn red_guest(mode:u64)->u64 {
    let mut cfg=*PCI;
    let bars=[0,4096,0,0,16384,0];
    if mode==2 { cfg[0x41]=0x98; }
    let found=pci::Layout::parse(&cfg,bars);
    if mode==2 { return if found==Err(pci::Error::Chain) {0x200} else {0xdead}; }
    let Ok(layout)=found else {return 0xdead;};
    if layout.common.bar!=4 || layout.common.offset!=0 ||
        layout.notification(1)!=Ok(0x3004) {return 0xdead;}
    let mut n=negotiation::Negotiation::new();
    if n.select(u64::MAX)!=Ok(negotiation::REQUIRED) || n.features_ok(11).is_err(){return 0xdead;}
    if mode==3 {return if n.authorize(false,8,8)==Err(negotiation::Error::NoGrant){0x300}else{0xdead};}
    if n.authorize(true,8,8).is_err(){return 0xdead;}
    let Ok(a)=queue::Arena::new(0x100000,queue::ARENA_BYTES) else{return 0xdead;};
    let mut q=queue::Queue::new(a,queue::Direction::Rx,1);
    for _ in 0..8 {if q.submit(2048).is_err(){return 0xdead;}}
    if q.submit(2048)!=Err(queue::Error::Full){return 0xdead;}
    if mode==4 {return if q.complete(1,8,0,2049)==Err(queue::Error::Length){0x400}else{0xdead};}
    q.stop();
    for i in (0..8).rev(){if q.complete(1,8,i,100).is_err(){return 0xdead;}}
    if mode==1 && q.drained().is_ok() && q.indices()==(8,8){0x13f}else{0xdead}
}
