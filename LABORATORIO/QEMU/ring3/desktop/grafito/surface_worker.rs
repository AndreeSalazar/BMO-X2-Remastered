//! CPL3 surface producer: only private sequence, loan writes and reply.
use crate::{
    call::request,
    stop,
    surface_protocol::{next_sequence, pixel},
};
const LOAN: *mut u32 = 0x404000 as *mut u32;

#[unsafe(export_name = "app_worker")]
#[inline(never)]
pub extern "C" fn worker(reply: u64, cmd: u64) -> ! {
    let seq = 0x402000 as *mut u64;
    let old = unsafe { seq.read_volatile() };
    if let Some(n) = next_sequence(cmd, old) {
        for j in 0..32 {
            unsafe {
                LOAN.add(j).write_volatile(pixel(reply, n, j as u64));
            }
        }
        unsafe {
            seq.write_volatile(n);
        }
        let _ = request(reply, 1, n, 1);
    }
    stop()
}
