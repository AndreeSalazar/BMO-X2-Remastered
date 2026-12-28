//! Puente local de Doom C. No expone un ABI entre procesos.
use crate::{AudioClock, Cadence};

// El adaptador C presta su estado alineado y exclusivo durante la llamada.
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_audio_clock_due(clock: &mut AudioClock, now: u64, frames: u32) -> u32 {
    let cadence = match frames {
        48 => Cadence::OneMs,
        96 => Cadence::TwoMs,
        144 => Cadence::ThreeMs,
        192 => Cadence::FourMs,
        240 => Cadence::FiveMs,
        _ => return 0,
    };
    clock.due(now, cadence)
}

use crate::{Mixer, Track};
use core::slice;

// El adaptador aporta el WAD inmutable y una ranura PCM disjunta.
// Las vistas viven solo durante la llamada; el estado Rust guarda offsets.
use crate::VoiceOrder;

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_order(
    asset: u32,
    channel: u32,
    volume: u32,
    pan: u32,
    track: u32,
) -> u64 {
    if asset > u16::MAX as u32 || channel > 15 || volume > 127 || pan > 254 || track > 1 {
        return 0;
    }
    VoiceOrder {
        asset: asset as u16,
        generation: 1,
        channel: channel as u8,
        volume: volume as u8,
        pan: pan as u8,
        track: if track == 0 {
            Track::Effects
        } else {
            Track::Secondary
        },
    }
    .pack()
    .unwrap_or(0)
}

fn wad_entry(wad: &[u8], asset: u16) -> Option<(usize, usize)> {
    let [b'I', b'W', b'A', b'D', a, b, c, d, e, f, g, h, ..] = *wad else {
        return None;
    };
    let count = u32::from_le_bytes([a, b, c, d]);
    let table = u32::from_le_bytes([e, f, g, h]) as usize;
    if u32::from(asset) >= count {
        return None;
    }
    let entry = table + usize::from(asset) * 16;
    let [a, b, c, d, e, f, g, h, ..] = *wad.get(entry..entry + 16)? else {
        return None;
    };
    Some((
        u32::from_le_bytes([a, b, c, d]) as usize,
        u32::from_le_bytes([e, f, g, h]) as usize,
    ))
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub unsafe extern "C" fn bmo_mix_submit(
    mixer: &mut Mixer,
    bank: *const u8,
    len: usize,
    word: u64,
) -> i32 {
    if bank.is_null() || len > isize::MAX as usize {
        return 0;
    }
    let Some(order) = VoiceOrder::read(word, 1) else {
        return 0;
    };
    let wad = unsafe { slice::from_raw_parts(bank, len) };
    let Some((offset, size)) = wad_entry(wad, order.asset) else {
        return 0;
    };
    order.play(mixer, wad, offset, size) as i32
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
    if bank.is_null()
        || out.is_null()
        || len > isize::MAX as usize
        || !matches!(samples, 96 | 192 | 288 | 384 | 480)
    {
        return;
    }
    let bank = unsafe { slice::from_raw_parts(bank, len) };
    let out = unsafe { slice::from_raw_parts_mut(out, samples) };
    mixer.render(bank, out);
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_open(mixer: &mut Mixer, master_percent: u32, limiter: u32) {
    *mixer = Mixer::default();
    mixer.master_gain(master_percent);
    mixer.limiter(limiter == 1);
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_track_gain(mixer: &mut Mixer, track: u32, gain: u32) {
    let track = match track {
        0 => Track::Effects,
        1 => Track::Secondary,
        _ => return,
    };
    mixer.track_gain(track, gain);
}

#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_mix_peaks(mixer: &Mixer) -> u64 {
    (u64::from(mixer.track_peak(Track::Secondary)) << 32)
        | u64::from(mixer.track_peak(Track::Effects))
}

const _: () = assert!(core::mem::size_of::<Mixer>() == 684 && core::mem::align_of::<Mixer>() == 4);
