//! Comparar cada region con el cuadro original sin construir una tercera imagen.
use desktop::{BLOCK, BLOCKS, Desktop, Error, HEIGHT, WIDTH};

pub fn check(desk: &Desktop, image: &[u32], pitch: usize) {
    const GUARD: u32 = 0xdeadbeef;
    let mut storage = [GUARD; BLOCK * BLOCK + 2];
    assert_eq!(desk.render_block(0, &mut storage), Err(Error::Length));
    let page = &mut storage[1..=BLOCK * BLOCK];
    assert_eq!(desk.render_block(0, &mut page[1..]), Err(Error::Length));
    for index in [BLOCKS, usize::MAX] {
        assert_eq!(desk.render_block(index, page), Err(Error::Region));
    }
    assert!(page.iter().all(|&v| v == GUARD));
    let mut count = 0;
    for index in 0..BLOCKS {
        page.fill(GUARD);
        let (x, y, w, h) = desk.render_block(index, page).unwrap();
        assert_eq!((x, y), ((index % 25) * 32, (index / 25) * 32));
        assert_eq!((w, h), (32, if y == 576 { 24 } else { 32 }));
        for row in 0..h {
            let start = (y + row) * pitch + x;
            assert_eq!(
                &page[row * BLOCK..row * BLOCK + w],
                &image[start..start + w]
            );
        }
        count += w * h;
        assert!(page[h * BLOCK..].iter().all(|&v| v == 0));
    }
    assert_eq!(count, WIDTH * HEIGHT);
    assert_eq!(storage[0], GUARD);
    assert_eq!(storage.last(), Some(&GUARD));
}
