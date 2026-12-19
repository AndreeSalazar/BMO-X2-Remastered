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
