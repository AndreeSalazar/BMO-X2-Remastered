//! Variante Q35, tablero acotado en Rust y scanline existente.
#![no_std]
#[path="../input/call.rs"]
#[allow(dead_code)]
mod call;
mod cabina;
mod spaces;
mod typeface;
use call::{request, expect, Reply};
use spaces::Spaces;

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
    fn draw(&mut self,view:&Spaces,count:u16,last:u8) {
        let y=self.y;
        let seat=view.seat();
        self.line.fill(if y<48 {0x101729} else {0x0b1020+((y as u32)>>5)*0x101});
        self.rect(20,15,17,17,0x5ef6dc);
        self.rect(24,19,9,9,0x101729);
        self.label(50,17,2,"BMO-X2_R",0xe9f1ff);
        self.label(522,17,2,"F2 CABINA",0x5ef6dc);
        self.label(662,17,2,"F3 SISTEMA",0xe9f1ff);
        if seat.panel==1 {
            self.cabin(count,last);
        } else {
            self.label(206,225,3,if seat.panel==2 {"SISTEMA / Q35"} else {"BMO-X2_R"},0xe9f1ff);
            self.label(206,268,2,"VISTA PREVIA DE CABINA",0x9aaecb);
        }
        self.rect(i32::from(seat.x),i32::from(seat.y),4,8,0x5ef6dc);
    }
}

fn note(index:usize,value:u64) {
    unsafe { (0x402000 as *mut u64).add(index).write_volatile(value); }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start() -> ! {
    let mut view=Spaces::default();
    let(mut seen,mut frame,mut count)=(0u64,0u64,0u16);
    let mut rx=0x10005;
    loop {
        match request(rx,1,0,0) {
            Reply(0,word)=>{
                let old_y=i32::from(view.seat().y);
                let change=if word==0x10003 || word==0x20003 {
                    view.release();
                    4
                } else {
                    let page=view.page;
                    if !view.input(word) {0}
                    else if view.page!=page {2}
                    else if word>>16==3 {1}
                    else {3}
                };
                if change!=0 {
                    count=count.saturating_add(1);
                    let seat=view.seat();
                    let new_y=i32::from(seat.y);
                    let panel=seat.panel;
                    let mut rows=0u64;
                    for y in 0..600 {
                        if change==1 && (y-old_y) as u32>=8 && (y-new_y) as u32>=8 &&
                           !(panel==1 && (232..264).contains(&y)) { continue; }
                        let line=unsafe { &mut *(0x402040 as *mut [u32;800]) };
                        Canvas{line,y}.draw(&view,count,change);
                        expect(request(rx+4,8,y as u64,1),0);
                        rows+=1;
                    }
                    frame+=1;
                    note(2,frame<<32|u64::from(view.seat().panel)<<8|u64::from(view.page));
                    note(4,u64::from(count)|u64::from(change)<<16);
                    note(5,rows);
                }
                seen+=1;
                note(0,seen);
            }
            Reply(-5 | -6,0)=>{}
            Reply(-2,0) if rx==0x10005=>{ view.release(); rx=0x20005; }
            _=>unsafe { core::arch::asm!("ud2",options(noreturn)) },
        }
    }
}
