//! Referencia de RGB sin ejecutar codigo privilegiado ni acceder al invitado.
#![forbid(unsafe_code)]
#[path = "../../ring3/desktop/compositor.rs"]
mod compositor;
use compositor::{Canvas, spaces::Spaces};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    let mut view = Spaces::default();
    for word in [0x1015a, 0x101e3, 0x1015a, 0x2015b, 0x1035a, u64::MAX] {
        assert!(!view.input(word));
    }
    view.release();
    assert!(!view.input(0x1015b));
    let mut line = [0; 800];
    let mut out = io::BufWriter::new(io::stdout().lock());
    for arg in std::env::args().skip(1) {
        let n = arg.parse::<u16>().unwrap();
        view.page = n as u8;
        view.panel = (n >> 8) as u8;
        for y in 0..600 {
            Canvas { line: &mut line, y }.draw(&view);
            for pixel in line {
                out.write_all(&pixel.to_be_bytes()[1..])?;
            }
        }
    }
    out.flush()
}
