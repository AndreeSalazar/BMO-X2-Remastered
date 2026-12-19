//! Banco de dos contextos. OFFER no concede escritura, CONSUMED la devuelve.
use super::{damage::Damage, Spaces, Reply, request, expect, note};
#[allow(dead_code)]
#[path="present_contract.rs"]
mod contract;
use contract::{Grant, Reject, admit};

const LOAN: *mut u32=0x404000 as *mut u32;
const COPY: *mut u32=0x402d00 as *mut u32;
const PENDING: *mut u64=0x402000 as *mut u64;
const TAG: *mut u64=0x402030 as *mut u64;
const OFFER: u64=0x100;
const DRAW: u64=0x200;
const CONSUMED: u64=0x300;
const REFUSED: u64=0x40;
const POISON: u32=0xde00ab;
const COUNT: usize=64;

pub fn surface(line: &mut [u32;800], y: i32) {
    if (y-184) as u32>=160 { return; }
    for (i,pixel) in line[320..480].iter_mut().enumerate() {
        let offset=((y-184)/20) as usize*8+i/20;
        *pixel=unsafe { COPY.add(offset).read() };
    }
}

fn fail() -> ! {
    unsafe { core::arch::asm!("ud2",options(noreturn)) }
}

fn turn(id: u64,cmd: u64,want: u64) {
    if let Reply(0,out)=request(id,1,cmd,1) {
        if out==want { return; }
    }
    fail()
}

fn draw(id: u64,n: u64) {
    turn(id,DRAW+n,n);
    turn(id,DRAW+n,REFUSED);
    turn(id,CONSUMED+(n^2),REFUSED);
    // Tras la respuesta, el escritor esta suspendido y LOAN es R/NX.
    for i in 0..COUNT {
        unsafe { COPY.add(i).write(LOAN.add(i).read()&0x00ff_ffff) }
    }
    // Liberar el origen DESPUES de copiar, antes de enviar filas.
    turn(id,CONSUMED+n,n);
    // El escritor ya uso de nuevo el mismo prestamo.
    if unsafe { LOAN.read() }!=POISON { fail(); }
    note(7,n);
}

pub fn event(view: &mut Spaces,word: u64,rx: u64) -> Damage {
    let current=u64::from(view.tokens[0]);
    if word==0x1013d && current==0 {
        let Reply(0,id)=request(rx+43,1,0,1) else { fail() };
        let retired=unsafe { TAG.read_volatile() };
        if retired!=0 {
            expect(request(retired,1,CONSUMED+1,1),-2);
            turn(id,CONSUMED+1,REFUSED);
        }
        view.tokens[0]=id as u32;
        let grant=Grant { surface:1,generation:(id>>16) as u32 };
        turn(id,OFFER+1,1);
        if admit(grant,grant,1,0,true,false).is_err() { fail(); }
        draw(id,1);
        note(5,id);
        return Damage::APP;
    }
    if current==0 { return Damage::NONE; }
    let grant=Grant { surface:1,generation:(current>>16) as u32 };
    if word==0x1013e {
        turn(current,OFFER+2,2);
        if admit(grant,grant,2,1,true,true)!=Err(Reject::Busy) { fail(); }
        if unsafe { LOAN.read() }!=POISON { fail(); }
        note(7,2);
    } else if word==0x10140 {
        turn(current,OFFER+3,3);
        if admit(grant,grant,3,1,true,false).is_err() { fail(); }
        draw(current,3);
        return Damage::APP;
    } else if word==0x1013f {
        expect(request(current,2,0,1),0);
        expect(request(current,1,CONSUMED+3,1),-2);
        view.tokens[0]=0;
        note(5,0);
        note(6,current);
        note(7,0);
        return Damage::APP;
    }
    Damage::NONE
}

#[inline(never)]
#[unsafe(export_name="app_worker")]
pub extern "C" fn run(reply: u64, cmd: u64) -> ! {
    let sequence=cmd&0xff;
    let pending=unsafe { PENDING.read_volatile() };
    let out=match cmd&!0xff {
        OFFER if pending==0 && (1..=3).contains(&sequence) => sequence,
        DRAW if pending==0 && (sequence==1 || sequence==3) => {
            let color=if sequence==1 { 0x2056ac } else { 0x30b875 };
            for i in 0..COUNT {
                unsafe { LOAN.add(i).write(color) }
            }
            unsafe { PENDING.write_volatile(sequence) };
            sequence
        }
        CONSUMED if pending!=0 && pending==sequence => {
            for i in 0..COUNT {
                unsafe { LOAN.add(i).write(POISON) }
            }
            unsafe { PENDING.write_volatile(0) };
            sequence
        }
        _ => REFUSED,
    };
    let _=request(reply,1,out,1);
    fail()
}
