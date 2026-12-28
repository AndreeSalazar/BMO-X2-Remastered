//! Referencia de RGB sin ejecutar codigo privilegiado ni acceder al invitado.
#![forbid(unsafe_code)]
#[path = "../../ring3/desktop/render/compositor.rs"]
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
    let mut view = Spaces::default();
    assert!(!view.input(0x20100));
    assert!(!view.input(0x20100));
    assert!(!view.input(0x20000));
    assert!(!view.input(0x20101));
    assert!(!view.input(0x30000));
    assert!(!view.input(0x1_0003_0101));
    // Tres movimientos hasta Cabina. La repeticion no debe volver a cerrarla.
    for _ in 0..3 {
        assert!(view.input(0x3a432));
    }
    assert_eq!((view.seat().x,view.seat().y),(550,24));
    assert!(view.input(0x20100));
    assert!(!view.input(0x20100));
    assert_eq!(view.seat().panel,1);
    view.release();
    assert!(view.input(0x20100));
    assert_eq!(view.seat().panel,0);
    let mut line = [0; 800];
    let mut out = io::BufWriter::new(io::stdout().lock());
    for arg in std::env::args().skip(1) {
        let mut view = Spaces::default();
        let mut fields = arg.split(',').map(|x| x.parse::<u16>().unwrap());
        let n = fields.next().unwrap();
        view.page = n as u8;
        if n >> 8 != 0 {
            assert!(view.input(0x1013a+(n as u64 >> 8)));
        }
        let x = fields.next().unwrap_or(400) as i16;
        let y = fields.next().unwrap_or(300) as i16;
        while (view.seat().x,view.seat().y) != (x,y) {
            let dx = (x-view.seat().x).clamp(-100,100) as u8;
            let dy = (y-view.seat().y).clamp(-100,100) as u8;
            assert!(view.input(0x30000 | ((dy as u64)<<8) | dx as u64));
        }
        for y in 0..600 {
            Canvas { line: &mut line, y }.draw(&view);
            for pixel in line {
                out.write_all(&pixel.to_be_bytes()[1..])?;
            }
        }
    }
    out.flush()
}
