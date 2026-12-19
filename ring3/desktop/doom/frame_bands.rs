//! Escalado XRGB por bandas exclusivas. El origen no comparte el destino.
#![forbid(unsafe_code)]

pub const SRC_W: usize = 640;
pub const SRC_H: usize = 400;
pub const WIDTH: usize = 800;
pub const HEIGHT: usize = 600;

#[derive(Debug, PartialEq, Eq)]
pub enum Error { Source, Band }

pub fn render_band(source: &[u32], first: usize, out: &mut [u32]) -> Result<(), Error> {
    if source.len() != SRC_W * SRC_H {
        return Err(Error::Source);
    }
    if out.is_empty() || !out.len().is_multiple_of(WIDTH)
        || first >= HEIGHT || out.len() / WIDTH > HEIGHT - first
    {
        return Err(Error::Band);
    }
    for (dy, row) in out.chunks_exact_mut(WIDTH).enumerate() {
        let base = (first + dy) * SRC_H / HEIGHT * SRC_W;
        let input = &source[base..base + SRC_W];
        render_row(input.try_into().unwrap(), row.try_into().unwrap());
    }
    Ok(())
}

#[inline(always)]
pub fn render_row(input: &[u32; SRC_W], row: &mut [u32; WIDTH]) {
    for (x, pixel) in row.iter_mut().enumerate() {
        *pixel = input[x * SRC_W / WIDTH] & 0x00ff_ffff;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_invalid_jobs_without_writes() {
        let source = vec![0; SRC_W * SRC_H];
        let mut output = vec![9; WIDTH * 2];
        assert_eq!(render_band(&source[..4], 0, &mut output), Err(Error::Source));
        assert_eq!(render_band(&source, HEIGHT - 1, &mut output), Err(Error::Band));
        assert_eq!(render_band(&source, usize::MAX, &mut output), Err(Error::Band));
        assert_eq!(render_band(&source, 0, &mut output[..WIDTH-1]), Err(Error::Band));
        assert_eq!(render_band(&source, 0, &mut []), Err(Error::Band));
        assert!(output.iter().all(|&p| p == 9));
    }

    #[test]
    fn last_band_uses_global_rows_and_masks_alpha() {
        let source: Vec<_> = (0..SRC_W * SRC_H).map(|i| 0xff00_0000 | i as u32).collect();
        let mut output = [0; WIDTH];
        render_band(&source, HEIGHT - 1, &mut output).unwrap();
        assert_eq!(output[0], (SRC_W * (SRC_H - 1)) as u32);
        assert_eq!(output[WIDTH - 1], (SRC_W * SRC_H - 1) as u32);
    }
}
