//! Productor del banco Q35 de prestamo de cuadro completo.
#![no_std]
#[allow(dead_code)]
#[path="../input/call.rs"]
mod call;
use call::{request,expect,Reply};

fn check(ok: bool) {
    if !ok { unsafe { core::arch::asm!("ud2",options(noreturn)) } }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(factory: u64) -> ! {
    let loan=0x404000 as *mut u32;
    for n in 1..=2 {
        let Reply(status,id)=request(factory,1,0,1);
        check(status==0 && id==(n<<16)|0x10);
        expect(request(factory,1,0,1),-4);
        for i in 0..640*400 {
            unsafe {
                check(loan.add(i).read_volatile()==0);
                loan.add(i).write_volatile(((i as u32)^(n as u32*0x10203)).rotate_left(5));
            }
        }
        expect(request(id,1,n,1),0);
        let Reply(code,receipt)=request(id,0,0,0);
        check(code==0 && receipt==n);
        expect(request(id,2,0,1),0);
        expect(request(id,1,n,1),-2);
    }
    let _=request(factory,2,0,1);
    loop { unsafe { core::arch::asm!("ud2",options(noreturn)) } }
}
