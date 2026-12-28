//! Un bloque cabe en una pagina. El ultimo puede tener filas de relleno.
use super::{Canvas, Desktop, Error, HEIGHT, WIDTH};

pub const BLOCK: usize = 32;
const COLUMNS: usize = WIDTH.div_ceil(BLOCK);
pub const BLOCKS: usize = COLUMNS * HEIGHT.div_ceil(BLOCK);
const _: () = assert!(BLOCK * BLOCK * size_of::<u32>() == 4096);

impl Desktop {
    /// Devuelve origen y dimensiones visibles. No exponer residuos en el borde.
    pub fn render_block(
        &self,
        index: usize,
        page: &mut [u32],
    ) -> Result<(usize, usize, usize, usize), Error> {
        if index >= BLOCKS {
            return Err(Error::Region);
        }
        if page.len() != BLOCK * BLOCK {
            return Err(Error::Length);
        }
        let x = index % COLUMNS * BLOCK;
        let y = index / COLUMNS * BLOCK;
        let w = BLOCK.min(WIDTH - x);
        let h = BLOCK.min(HEIGHT - y);
        if w != BLOCK || h != BLOCK {
            page.fill(0);
        }
        self.paint(Canvas {
            data: page,
            stride: BLOCK,
            left: x as i32,
            top: y as i32,
            right: (x + w) as i32,
            bottom: (y + h) as i32,
        });
        Ok((x, y, w, h))
    }
}
