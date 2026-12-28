//! ABI v0.1 de los extremos del driver. Solo la puerta resuelve autoridad.
//! Los numeros de slot pertenecen al perfil de arranque, no a esta biblioteca.
#![forbid(unsafe_code)]

use crate::call::{Reply, request};

const WAIT: u64 = 0;
const INVOKE: u64 = 1;

// Los constructores son internos al cliente medido. Un valor inventado
// tampoco concede autoridad aunque el cliente omita la biblioteca.
#[repr(transparent)]
pub(crate) struct Interrupt(pub(crate) u64);
#[repr(transparent)]
pub(crate) struct Publisher(pub(crate) u64);
#[repr(transparent)]
pub(crate) struct Cancellation(pub(crate) u64);
#[repr(transparent)]
pub(crate) struct Reset(pub(crate) u64);

impl Interrupt {
    #[inline(always)]
    pub fn wait(&self) -> Reply {
        request(self.0, 0, 0, WAIT)
    }
}

impl Publisher {
    #[inline(always)]
    pub fn send(&self, word: u64) -> Reply {
        request(self.0, 1, word, INVOKE)
    }

    #[inline(always)]
    pub fn space(&self, block: bool) -> Reply {
        request(self.0, block as u64, 0, WAIT)
    }
}

impl Cancellation {
    #[inline(always)]
    pub fn pending(&self) -> Reply {
        request(self.0, 2, 0, WAIT)
    }

    #[inline(always)]
    pub fn cancel(&self, ticket: u64) -> Reply {
        request(self.0, 2, ticket, INVOKE)
    }
}

impl Reset {
    // Consumir el valor. En exito se reinicia con contexto nuevo.
    #[inline(always)]
    pub fn finish(self) -> Reply {
        request(self.0, 3, 0, INVOKE)
    }
}
