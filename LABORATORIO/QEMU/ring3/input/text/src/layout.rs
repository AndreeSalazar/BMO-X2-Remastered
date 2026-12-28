use super::{Edit, Layout};

pub(super) enum Symbol {
    Char(char),
    Dead(char),
}

#[inline(never)]
pub(super) fn edit(k: u8, numeric: bool) -> Option<Edit> {
    use Edit::*;
    Some(match k {
        0x28 | 0x58 => Enter,
        0x2a => Backspace,
        0x2b => Tab,
        0x4a => Home,
        0x4d => End,
        0x4c => Delete,
        0x4f => Right,
        0x50 => Left,
        0x51 => Down,
        0x52 => Up,
        0x59 if !numeric => End,
        0x5a if !numeric => Down,
        0x5c if !numeric => Left,
        0x5e if !numeric => Right,
        0x5f if !numeric => Home,
        0x60 if !numeric => Up,
        0x63 if !numeric => Delete,
        _ => return None,
    })
}

#[inline(never)]
pub(super) fn symbol(
    layout: Layout,
    k: u8,
    shift: bool,
    caps: bool,
    num: bool,
    altgr: bool,
) -> Option<Symbol> {
    use Symbol::{Char, Dead};
    if altgr {
        return Some(match k {
            0x14 => Char('@'),
            0x08 => Char('\u{20ac}'),
            _ => return None,
        });
    }
    if (0x04..=0x1d).contains(&k) {
        return Some(Char(char::from(
            (if shift ^ caps { b'A' } else { b'a' }) + k - 4,
        )));
    }
    if (0x1e..=0x27).contains(&k) {
        let row = match (layout, shift) {
            (_, false) => b"1234567890",
            (Layout::Us, true) => b"!@#$%^&*()",
            (Layout::LatinAmerican, true) => b"!\"#$%&/()=",
        };
        return row
            .get(usize::from(k - 0x1e))
            .copied()
            .map(|byte| Char(char::from(byte)));
    }
    let general = match k {
        0x2c => Some(' '),
        0x54 => Some('/'),
        0x55 => Some('*'),
        0x56 => Some('-'),
        0x57 => Some('+'),
        0x59..=0x61 if num && !shift => Some(char::from(b'1' + k - 0x59)),
        0x62 if num && !shift => Some('0'),
        0x63 if num && !shift => Some('.'),
        _ => None,
    };
    if let Some(ch) = general {
        return Some(Char(ch));
    }

    if k == 0x64 {
        return Some(Char(if layout == Layout::Us {
            if shift { '|' } else { '\\' }
        } else if shift {
            '>'
        } else {
            '<'
        }));
    }
    if layout == Layout::LatinAmerican {
        if k == 0x2f {
            return Some(Dead(if shift { '\u{a8}' } else { '\u{b4}' }));
        }
        if k == 0x33 {
            return Some(Char(if shift ^ caps { '\u{d1}' } else { '\u{f1}' }));
        }
    }
    let row: &[u8; 12] = match (layout, shift) {
        (Layout::Us, false) => b"-=[]\\\\;'\x60,./",
        (Layout::Us, true) => b"_+{}||:\"~<>?",
        (Layout::LatinAmerican, false) => b"'\xbf +}} {|,.-",
        (Layout::LatinAmerican, true) => b"?\xa1 *]] [\xb0;:_",
    };
    row.get(k.checked_sub(0x2d)? as usize)
        .copied()
        .map(|byte| Char(char::from(byte)))
}

pub(super) fn compose(mark: char, ch: char) -> Option<char> {
    if ch == ' ' {
        return Some(mark);
    }
    let at = b"aeiouAEIOU"
        .iter()
        .position(|&byte| u32::from(byte) == ch as u32)?;
    let row: [u8; 10] = match mark {
        '\u{b4}' => [225, 233, 237, 243, 250, 193, 201, 205, 211, 218],
        '\u{a8}' => [228, 235, 239, 246, 252, 196, 203, 207, 214, 220],
        _ => return None,
    };
    row.get(at).copied().map(char::from)
}
