//! Reader-only bounded loan and private pixel cache. No rendering.
use crate::{
    call::{Reply, request},
    stop,
    surface_protocol::{command, rgb24, valid_receipt},
    windows::Window,
};
const LOAN: *const u32 = 0x404000 as *const u32;
pub const CACHE: *mut [[[u8; 3]; 32]; 2] = 0x402cc0 as *mut [[[u8; 3]; 32]; 2];

#[inline(never)]
pub fn refresh(i: usize, w: &mut Window) -> u64 {
    let command = command(w.seq);
    let Reply(status, seq) = request(u64::from(w.token), 1, command, 1);
    if status != 0 {
        return 0x200 | ((0 - status) as u64 & 255);
    }
    if !valid_receipt(w.seq, seq) {
        return 0x300 | (seq & 255);
    }
    // The worker has yielded; only its current R/NX loan is visible.
    for j in 0..32 {
        unsafe {
            let Some(dst) = (*CACHE).get_mut(i).and_then(|p| p.get_mut(j)) else {
                stop()
            };
            *dst = rgb24(LOAN.add(j).read_volatile());
        }
    }
    w.seq = seq as u8;
    0
}

#[inline(never)]
pub fn clear(i: usize) {
    unsafe {
        let Some(p) = (*CACHE).get_mut(i) else { stop() };
        p.fill([0; 3]);
    }
}
