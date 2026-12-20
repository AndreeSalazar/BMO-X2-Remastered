#![no_std]
#![forbid(unsafe_code)]

//! Teclas fisicas y escritura son contratos separados. El consumidor decide el foco.

mod layout;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Layout {
    Us,
    LatinAmerican,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Edit {
    Backspace,
    Delete,
    Left,
    Right,
    Up,
    Down,
    Home,
    End,
    Enter,
    Tab,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TextEvent {
    Insert(char),
    Edit { key: Edit, extend: bool },
}

pub struct TextInput {
    layout: Layout,
    focused: bool,
    held: [u64; 4],
    caps: bool,
    num: bool,
    accent: Option<char>,
}

impl TextInput {
    pub const fn new(layout: Layout) -> Self {
        Self {
            layout,
            focused: false,
            held: [0; 4],
            caps: false,
            num: false,
            accent: None,
        }
    }

    pub fn focus(&mut self, focused: bool) {
        if self.focused != focused {
            self.reset_session();
        }
        self.focused = focused;
    }

    pub fn reset_session(&mut self) {
        self.held = [0; 4];
        self.accent = None;
    }

    pub fn set_layout(&mut self, layout: Layout) {
        self.layout = layout;
        self.accent = None;
    }

    pub fn word(&mut self, word: u64, emit: impl FnMut(TextEvent)) {
        if word == 0x40000 {
            self.reset_session();
        }
        if word & !0x1ff == 0x10000 {
            self.key(word as u8, word & 0x100 != 0, emit);
        }
    }

    pub fn key(&mut self, usage: u8, down: bool, mut emit: impl FnMut(TextEvent)) {
        if !self.focused || usage < 4 {
            return;
        }
        let slot = &mut self.held[usize::from(usage / 64)];
        let bit = 1u64 << (usage % 64);
        if !down {
            *slot &= !bit;
            return;
        }
        if *slot & bit != 0 {
            return;
        }
        *slot |= bit;

        let mods = self.held[3] >> 32;
        let shift = mods & 0x22 != 0;
        let altgr = mods & 0x40 != 0 && self.layout == Layout::LatinAmerican;
        // Ctrl, Super y Alt izquierdo quedan para atajos. En US, RAlt tambien.
        if mods & 0x9d != 0 || (mods & 0x40 != 0 && !altgr) {
            self.accent = None;
            return;
        }
        match usage {
            0x29 => {
                self.accent = None;
                return;
            }
            0x39 => {
                self.caps = !self.caps;
                return;
            }
            0x53 => {
                self.num = !self.num;
                return;
            }
            _ => {}
        }
        if !altgr && let Some(key) = layout::edit(usage, self.num && !shift) {
            if self.accent.take().is_some() && key == Edit::Backspace {
                return;
            }
            emit(TextEvent::Edit { key, extend: shift });
            return;
        }
        let Some(symbol) = layout::symbol(self.layout, usage, shift, self.caps, self.num, altgr)
        else {
            return;
        };
        match symbol {
            layout::Symbol::Dead(mark) => {
                if let Some(old) = self.accent.replace(mark) {
                    emit(TextEvent::Insert(old));
                    if old == mark {
                        self.accent = None;
                    }
                }
            }
            layout::Symbol::Char(ch) => {
                if let Some(mark) = self.accent.take() {
                    if let Some(composed) = layout::compose(mark, ch) {
                        emit(TextEvent::Insert(composed));
                        return;
                    }
                    emit(TextEvent::Insert(mark));
                }
                emit(TextEvent::Insert(ch));
            }
        }
    }
}
