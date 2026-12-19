//! Variante apps para medir el recibo de consumo en una sola sesion.
#![no_std]
#[path="../../input/call.rs"]
#[allow(dead_code)]
mod call;
#[allow(dead_code)]
#[path = "../render/compositor.rs"]
mod compositor;
#[allow(dead_code)]
#[path = "../surface/damage.rs"]
mod damage;
#[cfg_attr(app_surface_rows,path="../surface/surface_rows.rs")]
#[cfg_attr(not(app_surface_rows),path="../surface/surface_ipc.rs")]
mod instances;

use call::{Reply, request, expect};
use compositor::{Canvas, spaces::Spaces};

fn note(offset: usize,value: u64) {
    unsafe { (0x402000 as *mut u64).add(offset).write_volatile(value) }
}

fn publish(view: &Spaces,token: u64,frame: u64,plan: damage::Damage) {
    let tag=frame<<32;
    note(2,tag | (1<<31));
    let Ok(n)=plan.submit(|y| {
        let line=unsafe { &mut *(0x402040 as *mut [u32;800]) };
        Canvas { line,y:i32::from(y) }.draw(view);
        expect(request(token,8,u64::from(y),1),0);
        Ok::<(),()>(())
    }) else { unsafe { core::arch::asm!("ud2",options(noreturn)) } };
    note(4,u64::from(n));
    note(2,tag);
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(reply: u64, command: u64) -> ! {
    if reply!=0 { instances::run(reply,command) }
    let mut view=Spaces::default();
    let mut count=0u64;
    let mut frame=0u64;
    let mut rx=0x10005;
    loop {
        match request(rx,1,0,0) {
            Reply(0,key) => {
                let plan=if key==0x10003 || key==0x20003 {
                    view.close_session();
                    damage::Damage::FULL
                } else {
                    instances::event(&mut view,key,rx)
                };
                if !plan.empty() {
                    frame+=1;
                    publish(&view,rx+4,frame,plan);
                }
                count+=1;
                note(0,count);
            }
            Reply(-5 | -6,0) => {}
            Reply(-2,0) if rx==0x10005 => { rx=0x20005; }
            _ => unsafe { core::arch::asm!("ud2",options(noreturn)) },
        }
    }
}
