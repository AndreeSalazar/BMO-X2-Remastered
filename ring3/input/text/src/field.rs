//! Estado del campo; no recibe IRQ, no dibuja y no accede al compositor.
use super::keyboard::{Edit, TextEvent};

pub const SIZE: usize = 36;

pub struct Field {
    pub cells: [u16; SIZE],
    pub len: u8,
    pub at: u8,
    pub anchor: u8,
}

impl Field {
    pub fn range(&self) -> (u8, u8) {
        (self.at.min(self.anchor), self.at.max(self.anchor))
    }

    pub fn event(&mut self, event: TextEvent) {
        let (a, b) = self.range();
        let (key, extend) = match event {
            TextEvent::Insert(ch) => {
                if ch as u32 <= 0xffff && (a != b || usize::from(self.len) < SIZE) {
                    self.replace(a, b, Some(ch as u16));
                }
                return;
            }
            TextEvent::Edit { key, extend } => (key, extend),
        };
        match key {
            Edit::SelectAll => {
                self.anchor = 0;
                self.at = self.len;
                return;
            }
            Edit::Backspace if a != b => self.replace(a, b, None),
            Edit::Delete => self.replace(a, if a != b { b } else { (a + 1).min(self.len) }, None),
            Edit::Backspace if a != 0 => self.replace(a - 1, a, None),
            Edit::Left => {
                self.at = if !extend && a != b {
                    a
                } else {
                    self.at.saturating_sub(1)
                }
            }
            Edit::Right => {
                self.at = if !extend && a != b {
                    b
                } else {
                    (self.at + 1).min(self.len)
                }
            }
            Edit::Home => self.at = 0,
            Edit::End => self.at = self.len,
            _ => return,
        }
        if !extend {
            self.anchor = self.at;
        }
    }

    // Desplazar solo dentro del arreglo local. Ningun puntero viene de IPC.
    fn replace(&mut self, a: u8, b: u8, value: Option<u16>) {
        let next = a + u8::from(value.is_some());
        if next > b {
            for src in (b..self.len).rev() {
                let Some(v) = self.cells.get(src as usize).copied() else {
                    return;
                };
                let Some(d) = self.cells.get_mut((src + next - b) as usize) else {
                    return;
                };
                *d = v;
            }
        } else {
            for src in b..self.len {
                let Some(v) = self.cells.get(src as usize).copied() else {
                    return;
                };
                let Some(d) = self.cells.get_mut((src + next - b) as usize) else {
                    return;
                };
                *d = v;
            }
        }
        if let Some(v) = value {
            let Some(d) = self.cells.get_mut(a as usize) else {
                return;
            };
            *d = v;
        }
        self.len = self.len + next - b;
        self.at = next;
        self.anchor = next;
    }
}
