//! Publicacion local de cuadros. Los dos buffers pertenecen al servicio.
//! El prestamo dura hasta publicar o descartar y no escapa por un puntero.
use super::{Desktop, Error, HEIGHT, WIDTH};

pub struct Draft<'a> {
    front: &'a mut [u32],
    pending: &'a mut [u32],
    stride: usize,
}

impl Desktop {
    pub fn prepare<'a>(
        &self,
        front: &'a mut [u32],
        pending: &'a mut [u32],
        stride: usize,
    ) -> Result<Draft<'a>, Error> {
        if stride < WIDTH {
            return Err(Error::Stride);
        }
        let size = stride.checked_mul(HEIGHT).ok_or(Error::Length)?;
        let front = front.get_mut(..size).ok_or(Error::Length)?;
        let pending = pending.get_mut(..(WIDTH * HEIGHT)).ok_or(Error::Length)?;
        self.render(pending, WIDTH)?;
        Ok(Draft {
            front,
            pending,
            stride,
        })
    }
}

impl Draft<'_> {
    /// Solo copiar la parte visible. Consumir el borrador evita publicar dos veces.
    pub fn publish(self) {
        for (dst, src) in self
            .front
            .chunks_exact_mut(self.stride)
            .zip(self.pending.chunks_exact(WIDTH))
        {
            dst[..WIDTH].copy_from_slice(src);
        }
    }
}

impl Drop for Draft<'_> {
    fn drop(&mut self) {
        // Higiene local al reutilizar. La retirada de PTE sigue a cargo de Ring 0.
        self.pending.fill(0);
    }
}
