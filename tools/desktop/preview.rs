//! Banco del anfitrion. La biblioteca carece de E/S y de asignador.
#[path = "../../ring3/desktop/surface/tile.rs"]
mod tile;
mod regions;
use desktop::{Desktop, Error, HEIGHT, WIDTH};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    const GUARD: u32 = 0xdeadbeef;
    let pitch = WIDTH + 7;
    let mut storage = vec![GUARD; 2 + pitch * HEIGHT];
    let mut scratch = vec![GUARD; WIDTH * HEIGHT + 2];
    let pending = &mut scratch[1..=WIDTH * HEIGHT];
    let mut desk = Desktop::default();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let target = &mut storage[1..1 + pitch * HEIGHT];
    assert_eq!(desk.render(target, WIDTH - 1), Err(Error::Stride));
    assert_eq!(desk.render(target, usize::MAX), Err(Error::Length));
    assert_eq!(
        desk.render(&mut target[..WIDTH * HEIGHT - 1], WIDTH),
        Err(Error::Length)
    );
    assert!(target.iter().all(|&x| x == GUARD));
    assert!(matches!(
        desk.prepare(target, pending, usize::MAX),
        Err(Error::Length)
    ));
    assert!(matches!(
        desk.prepare(target, pending, 799),
        Err(Error::Stride)
    ));
    assert!(matches!(
        desk.prepare(target, &mut pending[..100], pitch),
        Err(Error::Length)
    ));
    assert!(matches!(
        desk.prepare(&mut target[..100], pending, pitch),
        Err(Error::Length)
    ));
    assert!(pending.iter().chain(target.iter()).all(|&x| x == GUARD));
    assert!(!desk.scroll_by(i32::MIN));
    for (step, page) in [(0, 0), (300, 0), (500, 1), (i32::MAX, 2), (i32::MIN, 0)] {
        assert_eq!(desk.scroll_by(step), step != 0);
        assert_eq!(desk.page(), page);
        if page == 2 {
            assert!(!desk.scroll_by(i32::MAX));
        }
        let previous = target.to_vec();
        drop(desk.prepare(target, pending, pitch).unwrap());
        assert_eq!(previous, target);
        assert!(pending.iter().all(|&x| x == 0));
        desk.prepare(target, pending, pitch).unwrap().publish();
        assert!(pending.iter().all(|&x| x == 0));
        regions::check(&desk, target, pitch);
        for epoch in 2..=3 {
            let mut digest = 0;
            for i in 0..256 {
                let index = (8 + 2 * (i / 16)) * pitch + 18 + 2 * (i % 16);
                let word = tile::packet(epoch, i as u64);
                assert_eq!(
                    word,
                    (epoch << 32) | ((i as u64) << 24) | target[index] as u64
                );
                digest = tile::fold(digest, word);
            }
            assert_ne!(digest, 0);
        }
        for row in target.chunks_exact(pitch) {
            assert!(row[WIDTH..].iter().all(|&x| x == GUARD));
            for &rgb in &row[..WIDTH] {
                assert!(rgb <= 0xffffff);
                out.write_all(&rgb.to_be_bytes()[1..])?;
            }
        }
    }
    assert_eq!(scratch[0], GUARD);
    assert_eq!(scratch.last(), Some(&GUARD));
    assert_eq!(storage[0], GUARD);
    assert_eq!(storage.last(), Some(&GUARD));
    out.flush()
}
