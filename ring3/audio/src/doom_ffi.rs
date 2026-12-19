//! Puente local de Doom C. No expone un ABI entre procesos.
use crate::AudioClock;

// El adaptador C presta su estado alineado y exclusivo durante la llamada.
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn bmo_audio_clock_due(clock: &mut AudioClock, now: u64) -> u32 {
    clock.due(now)
}
