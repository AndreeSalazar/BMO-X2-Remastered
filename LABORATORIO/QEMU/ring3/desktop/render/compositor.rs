//! Compositor comun del invitado y su referencia RGB.
#![forbid(unsafe_code)]
#[path = "../workspace/spaces.rs"]
pub mod spaces;
#[path = "typeface.rs"]
mod typeface;
#[path = "horizon.rs"]
mod horizon;
use spaces::Spaces;

pub struct Canvas<'a> {
    pub line: &'a mut [u32; 800],
    pub y: i32,
}

impl Canvas<'_> {
    fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        if (self.y - y) as u32 >= h as u32 { return; }
        for i in x..x+w {
            if let Some(pixel) = self.line.get_mut(i as usize) {
                *pixel = color;
            }
        }
    }
}
