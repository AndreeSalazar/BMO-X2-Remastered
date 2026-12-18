//! Banco del anfitrion. La biblioteca carece de E/S y de asignador.
use desktop::{Desktop, Error, HEIGHT, WIDTH};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    const GUARD: u32 = 0xdeadbeef;
    let pitch = WIDTH + 7;
    let mut storage = vec![GUARD; 2 + pitch * HEIGHT];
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
    assert!(!desk.scroll_by(i32::MIN));
    for (step, page) in [(0, 0), (300, 0), (500, 1), (i32::MAX, 2), (i32::MIN, 0)] {
        assert_eq!(desk.scroll_by(step), step != 0);
        assert_eq!(desk.page(), page);
        if page == 2 {
            assert!(!desk.scroll_by(i32::MAX));
        }
        desk.render(target, pitch).unwrap();
        for row in target.chunks_exact(pitch) {
            assert!(row[WIDTH..].iter().all(|&x| x == GUARD));
            for &rgb in &row[..WIDTH] {
                assert!(rgb <= 0xffffff);
                out.write_all(&rgb.to_be_bytes()[1..])?;
            }
        }
    }
    assert_eq!(storage[0], GUARD);
    assert_eq!(storage.last(), Some(&GUARD));
    out.flush()
}
