//! Contratos de audio BMO en Ring 3. Sin dispositivo ni llamadas al kernel.
#![no_std]
#![deny(unsafe_code)]

mod clock;
mod mixer;
pub use clock::{AudioClock, Cadence};
pub use mixer::{Mixer, Track, VOICES, VoiceMeta};

#[cfg(feature = "doom-ffi")]
mod doom_ffi;
