//! Banco de dos bandas de una fila. El frente pertenece solo al coordinador.
#![no_std]
#[allow(dead_code)]
#[path = "../desktop/doom/frame_bands.rs"]
mod frame_bands;
mod band_share;
use band_share::Batch;
#[cfg(not(full_frame))]
use frame_bands::{SRC_W, WIDTH, render_row};

#[repr(C)]
struct Reply(i64,u64);

#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section=".call")]
extern "C" fn gate(_:u64,_:u64,_:u64,_:u64)->Reply {
    core::arch::naked_asm!("mov rax,rcx","syscall","ret");
}

unsafe extern "C" {
    fn timed(handle:u64, op:u64, data:u64, selector:u64)->Reply;
}
core::arch::global_asm!(
    ".global timed",
    "timed:",
    "push r12",
    "mov r12,rsp",
    "mov esp,0x402400",
    "call gate",
    "mov rsp,r12",
    "pop r12",
    "ret",
);

const READY: u64 = 7;
const JOB: u64 = 0x10004;
const RECEIPT: u64 = 0x10002;

fn call(h:u64,o:u64,d:u64,s:u64)->Reply { unsafe { timed(h,o,d,s) } }

fn witness(offset:usize, value:u64) {
    unsafe { (0x402000 as *mut u64).add(offset).write_volatile(value); }
}

fn park() -> ! { loop { core::hint::spin_loop(); } }

fn fail() -> ! { unsafe { core::arch::asm!("ud2",options(noreturn)); } }

fn send(h:u64, w:u64) {
    if call(h,1,w,1).0!=0 { fail() }
}

fn receive(h:u64)->Option<u64> {
    let ready=call(h,25_000_000,0,0);
    if ready.0 == -4 && ready.1 == 0 { return None; }
    if ready.0 != 0 || ready.1 != 1 { fail(); }
    let word=call(h,2,0,1);
    if word.0!=0 { fail(); }
    Some(word.1)
}

#[cfg(not(full_frame))]
fn paint(second:bool) {
    let source=0x404000 + if second { 4*SRC_W } else { 0 };
    unsafe {
        render_row(&*(source as *const [u32; SRC_W]),&mut *(0x406000 as *mut [u32;WIDTH]));
    }
}

#[cfg(not(full_frame))]
fn publish() {
    // El vecino se lee exclusivamente tras confirmar su recibo.
    for lane in 0..2 {
        let src=(0x406000+lane*4096) as *const u32;
        let dst=(0x408000+lane*4096) as *mut u32;
        for i in 0..WIDTH {
            unsafe { dst.add(i).write_volatile(src.add(i).read_volatile()); }
        }
    }
}

#[cfg(full_frame)]
fn paint(second:bool) {
    use frame_bands::{SRC_W,SRC_H,WIDTH,HEIGHT,render_band};
    let first=if second { HEIGHT/2 } else { 0 };
    unsafe {
        let input=core::slice::from_raw_parts(0x408000 as *const u32,SRC_W*SRC_H);
        let output=core::slice::from_raw_parts_mut(0x508000 as *mut u32,WIDTH*(HEIGHT/2));
        if render_band(input,first,output).is_err() { fail() }
    }
}

#[cfg(full_frame)]
fn publish() {
    // El descriptor 1 selecciona el par de mitades completas. Descriptor 0
    // conserva el frente anterior. Solo este coordinador puede escribirlo.
    use core::sync::atomic::{AtomicU64,Ordering};
    unsafe { (&*(0x402018 as *const AtomicU64)).store(1,Ordering::Release); }
}

#[unsafe(no_mangle)]
#[unsafe(link_section=".entry")]
pub extern "C" fn start(channel:u64,_finish:u64)->! {
    match channel {
        0x10002 => {
            let mut batch = Batch::new(1,2,2).unwrap_or_else(|| fail());
            let local = batch.claim(2).unwrap_or_else(|| fail());
            send(channel,0);
            if receive(channel)!=Some(READY) { fail() }
            let remote = batch.share(4,true).unwrap_or_else(|| fail());
            if local.band != 0 || remote.band != 1 { fail() }
            witness(2,remote.band.into());
            send(channel+256,JOB);
            paint(false);
            if !batch.complete(local) || batch.complete_frame() { fail() }
            witness(0,1);
            if receive(channel+256)!=Some(0) { fail() }
            send(channel+512,0);
            match receive(channel+512) {
                Some(RECEIPT) if batch.complete(remote) && batch.complete_frame() => {
                    publish();
                    witness(1,1);
                }
                Some(_) => witness(1,2),
                None => witness(1,3),
            }
        }
        0x10004 => {
            // Alta antes de recibir una banda; el tercer turno lleva el recibo.
            send(channel,READY);
            if receive(channel)!=Some(0) { fail() }
            send(channel+256,0);
            if receive(channel+256)!=Some(JOB) { fail() }
            paint(true);
            witness(0,1);
            if cfg!(missing_receipt) { park() }
            send(channel+512, if cfg!(stale_receipt) { RECEIPT - 0x10000 } else { RECEIPT });
            witness(1,1);
        }
        _ => fail(),
    }
    park()
}
