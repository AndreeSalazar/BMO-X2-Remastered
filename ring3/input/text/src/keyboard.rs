#[path = "layout.rs"]
mod layout;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Layout {
    Us,
    LatinAmerican,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Edit {
    Backspace,
    SelectAll,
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

    /// Entrada de una vista de distribucion fija. No se aplica a otros consumidores.
    pub fn word_latin(&mut self, word: u64, emit: impl FnMut(TextEvent)) {
        if word == 0x40000 {
            self.reset_session();
        }
        if word & !0x1ff == 0x10000 {
            self.mapped(Layout::LatinAmerican, word as u8, word & 0x100 != 0, emit);
        }
    }

    pub fn key(&mut self, usage: u8, down: bool, emit: impl FnMut(TextEvent)) {
        self.mapped(self.layout, usage, down, emit);
    }

    fn mapped(&mut self, layout: Layout, usage: u8, down: bool, mut emit: impl FnMut(TextEvent)) {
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
        let altgr = mods & 0x40 != 0 && layout == Layout::LatinAmerican;
        if mods & 0xdd == mods & 0x11 && mods & 0x11 != 0 && usage == 4 {
            self.accent = None;
            emit(TextEvent::Edit {
                key: Edit::SelectAll,
                extend: false,
            });
            return;
        }
        // Los otros atajos no producen texto.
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
        let Some(symbol) = layout::symbol(layout, usage, shift, self.caps, self.num, altgr) else {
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
