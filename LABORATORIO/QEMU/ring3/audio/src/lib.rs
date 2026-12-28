//! Contratos de audio BMO en Ring 3. Sin dispositivo ni llamadas al kernel.
#![no_std]
#![deny(unsafe_code)]

mod clock;
mod mixer;
mod order;
pub use clock::{AudioClock, Cadence};
pub use mixer::{Mixer, Track, VOICES, VoiceMeta};
pub use order::VoiceOrder;

#[cfg(feature = "doom-ffi")]
mod doom_ffi;
