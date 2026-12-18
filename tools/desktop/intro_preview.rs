//! Referencia de pixeles del anfitrion para contrastar la pantalla QEMU.
use desktop::{BLOCK, Desktop, HEIGHT, WIDTH, intro};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    let desk = Desktop::default();
    let mut tile = [0; BLOCK * BLOCK];
    let mut storage = vec![0; WIDTH * HEIGHT];
    let pixels: &mut [u32; WIDTH * HEIGHT] = storage.as_mut_slice().try_into().unwrap();
    let mut output = io::BufWriter::new(io::stdout().lock());
    assert!(!intro::expose(intro::FRAMES, &desk, &mut tile, pixels));
    for step in 0..intro::FRAMES {
        assert!(intro::expose(step, &desk, &mut tile, pixels));
        for line in pixels.chunks_exact(WIDTH) {
            let mut bytes = [0; WIDTH * 3];
            for (&p, rgb) in line.iter().zip(bytes.chunks_exact_mut(3)) {
                rgb.copy_from_slice(&p.to_be_bytes()[1..]);
            }
            output.write_all(&bytes)?;
        }
    }
    output.flush()
}
