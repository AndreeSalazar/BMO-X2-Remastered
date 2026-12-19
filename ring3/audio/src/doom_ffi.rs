//! Puente local de Doom C. No expone un ABI entre procesos.
use crate::{AudioClock, Cadence};

// El adaptador C presta su estado alineado y exclusivo durante la llamada.
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_audio_clock_due(clock: &mut AudioClock, now: u64, frames: u32) -> u32 {
    let cadence = match frames {
        48 => Cadence::OneMs,
        240 => Cadence::FiveMs,
        _ => return 0,
    };
    clock.due(now, cadence)
}

use crate::Mixer;
use core::slice;

// El adaptador aporta el WAD inmutable y una ranura PCM disjunta.
// Las vistas viven solo durante la llamada; el estado Rust guarda offsets.
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub unsafe extern "C" fn bmo_mix_play(
    mixer: &mut Mixer,
    channel: u32,
    bank: *const u8,
    len: usize,
    offset: usize,
    size: usize,
    volume: u32,
    pan: u32,
) -> i32 {
    if bank.is_null() || len > isize::MAX as usize {
        return 0;
    }
    let bank = unsafe { slice::from_raw_parts(bank, len) };
    mixer.play(channel as usize, bank, offset, size, volume, pan) as i32
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_stop(mixer: &mut Mixer, channel: u32) {
    mixer.stop(channel as usize);
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_gain(mixer: &mut Mixer, channel: u32, volume: u32, pan: u32) {
    mixer.gain(channel as usize, volume, pan);
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub unsafe extern "C" fn bmo_mix_render(
    mixer: &mut Mixer,
    bank: *const u8,
    len: usize,
    out: *mut i16,
    samples: usize,
) {
    if bank.is_null() || out.is_null() || len > isize::MAX as usize || !matches!(samples, 96 | 480)
    {
        return;
    }
    let bank = unsafe { slice::from_raw_parts(bank, len) };
    let out = unsafe { slice::from_raw_parts_mut(out, samples) };
    mixer.render(bank, out);
}

const _: () = assert!(core::mem::size_of::<Mixer>() == 580 && core::mem::align_of::<Mixer>() == 4);
