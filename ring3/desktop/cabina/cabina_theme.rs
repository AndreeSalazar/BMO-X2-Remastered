#![allow(dead_code)]
// Neon por defecto. Alternativas eligen el mismo layout al compilar.
#[cfg(not(any(cabina_grafito,cabina_menta)))]
pub(crate) const PALETTE:[u32;7]=[0x100c1b,0x261936,0xd5cde4,0xae9ebf,0x65edf2,0x1a112a,0x344065];
#[cfg(cabina_grafito)]
pub(crate) const PALETTE:[u32;7]=[0x16161a,0x24242b,0xd3d0d8,0xadaab4,0xc4b6e8,0x16161a,0xc4b6e8];
#[cfg(cabina_menta)]
pub(crate) const PALETTE:[u32;7]=[0x0b1020,0x1a2740,0xe9f1ff,0x9aaecb,0x5ef6dc,0x0b1020,0x5ef6dc];

pub(crate) const BG:u32=PALETTE[0];
pub(crate) const CARD:u32=PALETTE[1];
pub(crate) const INK:u32=PALETTE[2];
pub(crate) const DIM:u32=PALETTE[3];
pub(crate) const LIVE:u32=PALETTE[4];
pub(crate) const PANEL:u32=PALETTE[5];
pub(crate) const EDGE:u32=PALETTE[6];
pub(crate) const WAIT:u32=0xe9b86e;
