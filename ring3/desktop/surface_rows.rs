//! Cuadro sintetico de 640x400 por el mismo prestamo de una pagina.
use super::{damage::Damage, Spaces, Reply, request, expect, note};
#[allow(dead_code)]
#[path="present_contract.rs"]
mod contract;
use contract::{Grant, Reject, admit};

const LOAN: *mut u32=0x404000 as *mut u32;
const LINE: *mut u32=0x402040 as *mut u32;
const PENDING: *mut u64=0x402000 as *mut u64;
const W: usize=640;
const H: usize=400;
const OFFER: u64=0x10000;
const DRAW: u64=0x20000;
const CONSUMED: u64=0x30000;
const REFUSED: u64=0x8000;
const REUSED: u32=0x00de00ab;

pub fn surface(_: &mut [u32;800], _: i32) {}

fn stop() -> ! {
    unsafe { core::arch::asm!("ud2",options(noreturn)) }
}

fn turn(id: u64,msg: u64,want: u64) {
    if let Reply(0,out)=request(id,1,msg,1) {
        if out==want { return; }
    }
    stop()
}

fn publish(id: u64,output: u64,n: u64,visual: u64) {
    note(2,(visual<<32)|(1<<31));
    let mut dst_y=0;
    for y in 0..H {
        let code=(n<<9)|(y as u64+1);
        turn(id,DRAW|code,code);
        for x in 0..800 {
            let pixel=unsafe { LOAN.add(x*W/800).read() };
            unsafe { LINE.add(x).write(pixel&0xffffff) };
        }
        turn(id,CONSUMED|code,code);
        // La app ha reusado el prestamo. El compositor presenta su copia.
        if unsafe { LOAN.read() }!=REUSED { stop(); }
        let until=((y+1)*600).div_ceil(H);
        while dst_y<until {
            expect(request(output,8,dst_y as u64,1),0);
            dst_y+=1;
        }
    }
    note(4,dst_y as u64);
    note(2,visual<<32);
    note(7,n);
}

pub fn event(_: &mut Spaces,word: u64,rx: u64) -> Damage {
    let mut id=unsafe { (0x402028 as *const u64).read_volatile() };
    let last=unsafe { (0x402038 as *const u64).read_volatile() };
    let (n,busy,visual) = match word {
        0x1013d if id==0 => {
            let Reply(0,new)=request(rx+43,1,0,1) else { stop() };
            id=new;
            note(5,id);
            (1,false,2)
        }
        0x1013e if last==1 => (2,true,2),
        0x10140 if last==2 => (3,false,3),
        _ => return Damage::NONE,
    };
    let grant=Grant { surface:1,generation:(id>>16) as u32 };
    turn(id,OFFER|n,n);
    match admit(grant,grant,n,last,true,busy) {
        Ok(()) => publish(id,rx+4,n,visual),
        Err(Reject::Busy) => note(7,n),
        _ => stop(),
    }
    Damage::NONE
}

#[inline(never)]
#[unsafe(export_name="app_worker")]
pub extern "C" fn run(reply: u64,cmd: u64) -> ! {
    let code=cmd&0xffff;
    let n=code>>9;
    let row=code&511;
    let pending=unsafe { PENDING.read_volatile() };
    let out=match cmd&!0xffff {
        OFFER if pending==0 && (1..=3).contains(&code) => code,
        DRAW if pending==0 && (n==1 || n==3) && (1..=H as u64).contains(&row) => {
            let y=(row-1) as u32;
            for x in 0..W {
                let x=x as u32;
                let r=(x+n as u32*31)&255;
                let g=(y*3+n as u32*17)&255;
                let b=(x^y^n as u32*53)&255;
                unsafe { LOAN.add(x as usize).write((r<<16)|(g<<8)|b) }
            }
            unsafe { PENDING.write_volatile(code) };
            code
        }
        CONSUMED if code!=0 && pending==code => {
            unsafe {
                LOAN.write(REUSED);
                PENDING.write_volatile(0);
            }
            code
        }
        _ => REFUSED,
    };
    let _=request(reply,1,out,1);
    stop()
}
