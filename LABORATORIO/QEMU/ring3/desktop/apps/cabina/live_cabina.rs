//! Variante Q35, tablero acotado en Rust y scanline existente.
#![no_std]
#[path="../../../input/call.rs"]
#[allow(dead_code)]
mod call;
mod cabina;
#[path = "../../workspace/spaces.rs"]
mod spaces;
#[path = "../../render/typeface.rs"]
mod typeface;
use call::{request, expect, Reply};
use spaces::Spaces;
use cabina::{Journal, BG, LIVE};

pub struct Canvas<'a> { line:&'a mut [u32;800], y:i32 }

impl Canvas<'_> {
    fn rect(&mut self,x:i32,y:i32,w:i32,h:i32,color:u32) {
        if (self.y-y) as u32>=h as u32 { return; }
        for i in x..x+w {
            if let Some(p)=self.line.get_mut(i as usize) { *p=color; }
        }
    }

    fn label(&mut self,x:i32,y:i32,k:i32,text:&str,color:u32) {
        if ((self.y-y) as u32)<(7*k) as u32 { self.text(x,y,k,text,color); }
    }

    #[inline(never)]
    fn draw(&mut self,view:&Spaces,journal:&Journal) {
        let seat=view.seat();
        self.line.fill(BG);
        self.label(522,17,2,"F2 CABINA",LIVE);
        if seat.panel==1 {
            self.cabin(journal);
        }
        self.rect(i32::from(seat.x),i32::from(seat.y),4,8,LIVE);
    }
}

fn note(index:usize,value:u64) {
    unsafe { (0x402000 as *mut u64).add(index).write_volatile(value); }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start() -> ! {
    let mut view=Spaces::default();
    let(mut seen,mut frame)=(0u64,0u64);
    let mut journal=Journal::default();
    let mut held=0u8;
    let mut rx=0x10005;
    loop {
        match request(rx,1,0,0) {
            Reply(0,word)=>{
                let old_y=i32::from(view.seat().y);
                let change=if word==0x10003 || word==0x20003 {
                    view.release();
                    held=0;
                    // El mismo control de generacion de la ruta live normal:
                    // si la solicitud fuese admitida, el banco falla.
                    let reply=request((rx+4)^0x30000,8,0,1);
                    note(1,reply.0 as u64);
                    expect(reply,-2);
                    4
                } else if matches!(word,0x10040|0x10140|0x10041|0x10141) {
                    let bit=1<<(word&1);
                    if word&256==0 {
                        held&=!bit;
                        0
                    } else if held&bit!=0 {0}
                    else {
                        held|=bit;
                        if view.seat().panel!=1 {0}
                        else if bit==1 {journal.events=!journal.events; 5}
                        else if journal.events {journal.filter=!journal.filter; 5}
                        else {0}
                    }
                } else {
                    let page=view.page;
                    if !view.input(word) {0}
                    else if view.page!=page {2}
                    else if word>>16==3 {1}
                    else {3}
                };
                if change!=0 {
                    if change!=5 {journal.record(change);}
                    let seat=view.seat();
                    let new_y=i32::from(seat.y);
                    let panel=seat.panel;
                    let mut rows=0u64;
                    for y in 0..600 {
                        if change==1 && (y-old_y) as u32>=8 && (y-new_y) as u32>=8 &&
                           !(panel==1 && if journal.events {(225..321).contains(&y)} else {(232..264).contains(&y)}) { continue; }
                        let line=unsafe { &mut *(0x402040 as *mut [u32;800]) };
                        Canvas{line,y}.draw(&view,&journal);
                        expect(request(rx+4,8,y as u64,1),0);
                        rows+=1;
                    }
                    frame+=1;
                    note(2,frame<<32|u64::from(view.seat().panel)<<8|u64::from(view.page));
                    note(4,u64::from(journal.total)|u64::from(journal.recent[0])<<16);
                    note(5,rows);
                    note(6,u64::from(journal.lost())|u64::from(journal.events)<<16|u64::from(journal.filter)<<17);
                    note(7,u64::from(u32::from_le_bytes(journal.recent)));
                }
                seen+=1;
                note(0,seen);
            }
            Reply(-5 | -6,0)=>{}
            Reply(-2,0) if rx==0x10005=>{ view.release(); held=0; rx=0x20005; }
            _=>unsafe { core::arch::asm!("ud2",options(noreturn)) },
        }
    }
}
