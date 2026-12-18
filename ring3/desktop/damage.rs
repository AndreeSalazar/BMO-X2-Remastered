//! Una fila es la unidad minima de INVOKE. Intervalos semiabiertos,
//! ordenados y sin duplicados. El plan se consume al enviarlo.
#![forbid(unsafe_code)]

pub const HEIGHT: u16 = 600;

pub struct Damage {
    first: core::ops::Range<u16>,
    second: core::ops::Range<u16>,
}

impl Damage {
    pub const NONE: Self = Self::band(0, 0);
    pub const FULL: Self = Self::band(0, HEIGHT);
    pub const APP: Self = Self::band(168, 388);
    pub const PANEL: Self = Self { first: 17..31, second: 167..375 };

    const fn band(start: u16, end: u16) -> Self {
        Self { first: start..end, second: 0..0 }
    }

    pub fn cursor(old: i16, new: i16) -> Self {
        let a = (old.min(new) as u16).min(HEIGHT);
        let b = (old.max(new) as u16).min(HEIGHT);
        let end = (a + 16).min(HEIGHT);
        Self { first: a..end, second: b.max(end)..(b + 16).min(HEIGHT) }
    }

    // El fondo varia entre 48 y 490. En la parte inferior solo cambian
    // el titulo y los nueve selectores. Incluir ambos cursores y el foco.
    pub fn switch(old: i16, new: i16, panel_changed: bool) -> Self {
        let top = if panel_changed { 17 } else { 48 };
        let first = top.min(old.min(new) as u16);
        let end = (old.max(new) as u16).saturating_add(16).clamp(491, HEIGHT);
        Self { first: first..end, second: end.max(497)..569 }
    }

    // Indicio del trabajador. Un bit por fila local. Ni una direccion
    // ni un permiso. Ante formato desconocido refrescar la superficie.
    pub fn tile(bits: u64) -> Self {
        if bits == 0 { return Self::NONE; }
        if bits > u32::MAX as u64 { return Self::band(184, 344); }
        let mask = bits as u32;
        Self::band(184 + 5*mask.trailing_zeros() as u16, 344 - 5*mask.leading_zeros() as u16)
    }

    pub fn empty(&self) -> bool {
        self.first.is_empty() && self.second.is_empty()
    }

    pub(super) fn rows(&self) -> impl Iterator<Item=u16> {
        self.first.clone().chain(self.second.clone())
    }

    // El receptor solo puede anunciar exito tras aceptar todas las filas.
    pub fn submit<E>(self, mut row: impl FnMut(u16) -> Result<(), E>) -> Result<u16, E> {
        let mut count = 0;
        for y in self.rows() {
            row(y)?;
            count += 1;
        }
        Ok(count)
    }
}
