//! Contratos de audio BMO en Ring 3. Sin dispositivo ni llamadas al kernel.
#![no_std]
#![deny(unsafe_code)]

mod clock;
pub use clock::{AudioClock, Cadence};

#[cfg(feature = "doom-ffi")]
mod doom_ffi;
