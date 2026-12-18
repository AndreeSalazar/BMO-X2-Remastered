//! Reproducir el diario del lector con el compositor real en el anfitrion.
#![forbid(unsafe_code)]
#[path = "../../ring3/desktop/navigation.rs"]
mod navigation;

use desktop::{Desktop, HEIGHT, WIDTH};
use navigation::Navigation;
use std::io::{self, Write};

fn controls() {
    let mut nav = Navigation::new();
    for word in [0x1015b, 0x101e3, 0x1015b, 0x2015a, 0x1035a, u64::MAX] {
        nav.event(word);
        assert_eq!(nav.snapshot(), 0);
    }
    nav.disconnect();
    nav.event(0x1015a);
    assert_eq!(nav.snapshot(), 0);
}

fn main() -> io::Result<()> {
    controls();
    let mut nav = Navigation::new();
    let mut desk = Desktop::default();
    let mut pixels = vec![0; WIDTH * HEIGHT];
    let mut output = io::BufWriter::new(io::stdout().lock());
    for item in std::env::args().skip(1) {
        let (word, expected) = item.split_once(',').unwrap();
        nav.event(word.parse().unwrap());
        let state = nav.snapshot();
        assert_eq!(state, expected.parse::<u64>().unwrap());
        let page = state as u32 as i32;
        if desk.scroll_by((page - desk.page() as i32) * WIDTH as i32) {
            assert_eq!(desk.page(), page as usize);
            desk.render(&mut pixels, WIDTH).unwrap();
            for pixel in &pixels {
                output.write_all(&pixel.to_be_bytes()[1..])?;
            }
        }
    }
    output.flush()
}
