#![no_std]
#![forbid(unsafe_code)]

//! Teclas fisicas y escritura son contratos separados. El consumidor decide el foco.

mod keyboard;
pub use keyboard::{Edit, Layout, TextEvent, TextInput};
