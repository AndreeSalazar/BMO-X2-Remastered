//! Compositor de prueba. Recibe solo el prestamo de una superficie XRGB.
#![no_std]
#![forbid(unsafe_code)]
#[path = "render/frame.rs"]
mod frame;
#[cfg(intro)]
#[path = "render/intro.rs"]
pub mod intro;
#[path = "render/region.rs"]
mod region;
pub use region::{BLOCK, BLOCKS};
#[path = "render/skyline.rs"]
mod skyline;
pub use frame::Draft;
#[path = "render/typeface.rs"]
mod typeface;

pub const WIDTH: usize = 800;
pub const HEIGHT: usize = 600;
const LAST: i32 = 2 * WIDTH as i32;
const MINT: u32 = 0x55ffe0;
const ICE: u32 = 0xe9eeff;
const NIGHT: u32 = 0x0d1127;
const NAMES: [&str; 3] = ["INICIO", "CABINA", "SISTEMA"];

#[derive(Default)]
pub struct Desktop {
    scroll: i32,
}

#[derive(Debug, PartialEq)]
pub enum Error {
    Stride,
    Length,
    Region,
}

impl Desktop {
    /// Devuelve true solo cuando cambia la vista y hace falta dibujar.
    pub fn scroll_by(&mut self, pixels: i32) -> bool {
        let old = self.scroll;
        self.scroll = old.saturating_add(pixels).clamp(0, LAST);
        old != self.scroll
    }

    pub fn page(&self) -> usize {
        (self.scroll as usize + WIDTH / 2) / WIDTH
    }

    /// El paso se expresa en pixeles. No tocar el relleno entre filas.
    pub fn render(&self, pixels: &mut [u32], stride: usize) -> Result<(), Error> {
        if stride < WIDTH {
            return Err(Error::Stride);
        }
        let size = stride.checked_mul(HEIGHT).ok_or(Error::Length)?;
        self.paint(Canvas {
            data: pixels.get_mut(..size).ok_or(Error::Length)?,
            stride,
            left: 0,
            top: 0,
            right: WIDTH as i32,
            bottom: HEIGHT as i32,
        });
        Ok(())
    }

    fn paint(&self, mut canvas: Canvas<'_>) {
        skyline::draw(&mut canvas, self.scroll);
        for n in 1..3 {
            let x = WIDTH as i32 * n - self.scroll;
            if x.abs() < 720 {
                canvas.panel(x, n as usize);
            }
        }
        canvas.bars(self.page());
    }
}

struct Canvas<'a> {
    data: &'a mut [u32],
    stride: usize,
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
}

impl Canvas<'_> {
    // Coordenadas internas acotadas por el compositor. Recorte antes del indice.
    fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        let start = x.max(self.left);
        let end = (x + w).min(self.right);
        if start >= end {
            return;
        }
        let left = (start - self.left) as usize;
        let right = (end - self.left) as usize;
        for j in y.max(self.top)..(y + h).min(self.bottom) {
            let row = (j - self.top) as usize * self.stride;
            self.data[row + left..row + right].fill(color);
        }
    }

    fn face(&mut self, x: i32, y: i32, k: i32) {
        for (i, bits) in [
            0x3fc, 0x402, 0x801, 0x999, 0x999, 0x801, 0x891, 0x879, 0x402, 0x3fc,
        ]
        .iter()
        .enumerate()
        {
            for j in 0..12 {
                if bits & (1 << j) != 0 {
                    self.rect(x + j * k, y + i as i32 * k, k, k, MINT);
                }
            }
        }
    }

    fn bars(&mut self, page: usize) {
        self.rect(0, 0, 800, 44, NIGHT);
        self.face(22, 12, 2);
        self.text(60, 15, 2, "BMO-X2_R", ICE);
        self.text(617, 15, 2, "ESPACIO", 0xa9afd4);
        self.text(716, 15, 2, ["01", "02", "03"][page], MINT);
        self.text(742, 15, 2, "/ 03", ICE);
        for i in 0..3 {
            self.rect(
                366 + i * 26,
                20,
                16,
                4,
                if i as usize == page { MINT } else { 0x424565 },
            );
        }
        self.rect(0, 544, 800, 56, NIGHT);
        self.rect(0, 544, 800, 1, 0x454473);
        self.text(22, 565, 2, "<", MINT);
        self.text(766, 565, 2, ">", MINT);
        for (i, name) in NAMES.iter().enumerate() {
            let x = 163 + i as i32 * 164;
            let ink = if page == i {
                self.rect(x, 551, 145, 42, 0x1b3142);
                self.rect(x + 44, 591, 57, 2, MINT);
                MINT
            } else {
                0xb7bad9
            };
            self.text(x + 21, 565, 2, ["01", "02", "03"][i], ink);
            self.text(x + 55, 565, 2, name, ink);
        }
    }

    fn panel(&mut self, dx: i32, page: usize) {
        let x = dx + 130;
        self.rect(x + 8, 159, 540, 270, 0x070c20);
        self.rect(x, 151, 540, 270, 0x545982);
        self.rect(x + 2, 153, 536, 266, NIGHT);
        self.rect(x, 151, 540, 4, MINT);
        self.text(x + 32, 184, 4, NAMES[page], ICE);
        self.text(x + 388, 193, 2, "VISTA LOCAL", MINT);
        let lines = if page == 1 {
            [
                ("ENTRADA", "DESPLAZAMIENTO"),
                ("SERVICIOS", "SIN CONECTAR"),
                ("DISPOSITIVOS", "SIN PERMISOS"),
            ]
        } else {
            [
                ("SUPERFICIE", "800 X 600"),
                ("FORMATO", "XRGB8888"),
                ("COMPOSITOR", "RUST"),
            ]
        };
        for (j, (name, value)) in lines.iter().enumerate() {
            let y = 253 + j as i32 * 56;
            self.rect(x + 32, y - 19, 476, 1, 0x363655);
            self.text(x + 32, y, 2, name, 0xb7bad9);
            self.text(x + 505 - value.len() as i32 * 12, y, 2, value, ICE);
        }
    }
}
