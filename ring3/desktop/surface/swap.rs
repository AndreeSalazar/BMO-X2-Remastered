//! Pareja XRGB para un unico compositor. El prestamo exclusivo impide
//! cambiar el frente mientras alguien conserva una referencia a sus filas.
#![no_std]
#![forbid(unsafe_code)]

pub mod damage;
use damage::{Damage, HEIGHT};

pub type Row = [u32; 800];

#[derive(Debug, PartialEq)]
pub enum Error {
    Size,
    Busy,
    Empty,
    Exhausted,
    Draw,
    Stale,
}

pub struct Pair<'a> {
    front: &'a mut [Row],
    back: &'a mut [Row],
    repair: Damage,
    serial: u64,
    pending: Option<u64>,
}

impl<'a> Pair<'a> {
    pub fn new(front: &'a mut [Row], back: &'a mut [Row]) -> Result<Self, Error> {
        if front.len() != HEIGHT as usize || back.len() != front.len() {
            return Err(Error::Size);
        }
        Ok(Self { front, back, repair: Damage::FULL, serial: 0, pending: None })
    }

    pub fn visible(&self) -> &[Row] {
        self.front
    }

    // Copiar solo las filas que difieren del frente anterior. Tambien
    // repara una entrega abandonada o un dibujo fallido a media fila.
    pub fn prepare(&mut self, plan: Damage,
                   mut draw: impl FnMut(u16, &mut Row) -> bool) -> Result<u64, Error> {
        if self.pending.is_some() { return Err(Error::Busy); }
        if plan.empty() { return Err(Error::Empty); }
        let next = self.serial.checked_add(1).ok_or(Error::Exhausted)?;
        for y in self.repair.rows() {
            self.back[y as usize] = self.front[y as usize];
        }
        self.repair = plan;
        for y in self.repair.rows() {
            if !draw(y, &mut self.back[y as usize]) {
                return Err(Error::Draw);
            }
        }
        self.serial = next;
        self.pending = Some(next);
        Ok(next)
    }

    // Serie local de esta pareja, sin autoridad sobre recursos del kernel.
    // Una confirmacion tardia no puede publicar el siguiente borrador.
    pub fn finish(&mut self, serial: u64, publish: bool) -> Result<(), Error> {
        if self.pending != Some(serial) { return Err(Error::Stale); }
        if publish {
            core::mem::swap(&mut self.front, &mut self.back);
        }
        self.pending = None;
        Ok(())
    }
}
