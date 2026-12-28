//! Variante Q35: el lector entrega HID real al adaptador C de Doom.
#![no_std]
#[path="../../input/call.rs"]
#[allow(dead_code)]
mod call;
use call::{Reply,request};

const INPUT: *mut u8 = 0x402100 as *mut u8;
unsafe extern "C" {
    fn bmo_input_focus(state: *mut u8, focus: i32);
    fn bmo_input_word(state: *mut u8, word: u64);
    fn bmo_input_key(state: *mut u8) -> u32;
    fn bmo_input_mouse(state: *mut u8, buttons: *mut i32, dx: *mut i32, dy: *mut i32) -> i32;
}

fn note(slot: usize, value: u64) {
    unsafe { (0x402000 as *mut u64).add(slot).write_volatile(value) }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start() -> ! {
    let mut rx = if unsafe { (0x402008 as *const u32).read_volatile() } == 0x20005 {
        0x20005
    } else { 0x10005 };
    let mut count=0;
    let mut focused=false;
    loop {
        match request(rx,1,0,0) {
            Reply(0,word) => {
                let admitted = if word == 0x1013d && !focused {
                    // F4 abre el destino del banco; Super vuelve al gestor.
                    focused=true;
                    unsafe { bmo_input_focus(INPUT,1) };
                    false
                } else if word==0x10003 || word==0x20003 || word==0x101e3 || word==0x101e7 {
                    if focused {
                        focused=false;
                        unsafe { bmo_input_focus(INPUT,0) };
                    }
                    false
                } else {
                    let tag=word>>16;
                    focused && (tag==2 || tag==3 || tag==1 && (word&255)!=0x3d
                                             && word&255!=0xe3 && word&255!=0xe7)
                };
                if admitted {
                    unsafe { bmo_input_word(INPUT,word) };
                }
                let mut keys=0usize;
                while keys<64 {
                    let key=unsafe { bmo_input_key(INPUT) };
                    if key==0 { break; }
                    unsafe { (0x402600 as *mut u32).add(keys).write_volatile(key) };
                    keys+=1;
                }
                let (mut buttons,mut dx,mut dy)=(0,0,0);
                let mouse=unsafe { bmo_input_mouse(INPUT,&mut buttons,&mut dx,&mut dy) };
                note(2,word);
                note(3,(focused as u64) | ((admitted as u64)<<1));
                note(4,keys as u64);
                note(5,((mouse as u64)<<56) | ((buttons as u64)<<32)
                        | ((dy as u16 as u64)<<16) | (dx as u16 as u64));
                count+=1;
                note(0,count);
            }
            Reply(-5 | -6,0) => {}
            Reply(-2,0) if rx==0x10005 => {
                focused=false;
                unsafe { bmo_input_focus(INPUT,0) };
                rx=0x20005;
            }
            _ => unsafe { core::arch::asm!("ud2",options(noreturn)) },
        }
    }
}
