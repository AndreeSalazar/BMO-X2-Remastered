use bmo_ring3_text::{Edit, Layout, TextEvent, TextInput};
use orquestador_usb_hid_boot::{InputEvent, InputState};

fn tap(t: &mut TextInput, k: u8, out: &mut Vec<TextEvent>) {
    t.key(k, true, |e| out.push(e));
    t.key(k, false, |e| out.push(e));
}

#[test]
fn hid_reports_to_spanish_text() {
    let mut hid = InputState::default();
    let mut input = TextInput::new(Layout::LatinAmerican);
    let mut out = Vec::new();
    input.focus(true);
    let mut send = |mods, key| {
        hid.keyboard(&[mods, 0, key, 0, 0, 0, 0, 0], |event| {
            if let InputEvent::Key { usage, down } = event {
                input.key(usage, down, |e| out.push(e));
            }
        })
        .unwrap();
    };
    for key in [0x11, 0x2f, 0x18, 0x33, 0x1d] {
        send(0, key);
        send(0, 0);
    }
    send(0x40, 0x14);
    send(0, 0);
    send(2, 0x2f);
    send(0, 0);
    send(0, 0x18);
    send(0, 0);
    let text: String = out
        .iter()
        .filter_map(|e| match e {
            TextEvent::Insert(ch) => Some(*ch),
            _ => None,
        })
        .collect();
    assert_eq!(text, "n\u{fa}\u{f1}z@\u{fc}");
}

#[test]
fn focus_disconnect_shortcuts_and_bad_words_do_not_type() {
    let mut t = TextInput::new(Layout::LatinAmerican);
    let mut out = Vec::new();
    tap(&mut t, 0x04, &mut out);
    t.focus(true);
    tap(&mut t, 0x2f, &mut out);
    t.focus(false);
    tap(&mut t, 0x08, &mut out);
    t.focus(true);
    t.word(0x101e3, |e| out.push(e));
    t.word(0x10104, |e| out.push(e));
    t.word(0x40000, |e| out.push(e));
    for word in [0x710104, 0x20100, 0x300ff, 0x10100, 0x10104, 0x10104] {
        t.word(word, |e| out.push(e));
    }
    assert_eq!(out, [TextEvent::Insert('a')]);
}

#[test]
fn caps_shift_keypad_and_editing_are_separate() {
    let mut t = TextInput::new(Layout::Us);
    let mut out = Vec::new();
    t.focus(true);
    tap(&mut t, 0x39, &mut out);
    tap(&mut t, 4, &mut out);
    t.key(0xe1, true, |e| out.push(e));
    tap(&mut t, 4, &mut out);
    tap(&mut t, 0x50, &mut out);
    t.key(0xe1, false, |e| out.push(e));
    tap(&mut t, 0x53, &mut out);
    tap(&mut t, 0x59, &mut out);
    tap(&mut t, 0x28, &mut out);
    assert_eq!(
        out,
        [
            TextEvent::Insert('A'),
            TextEvent::Insert('a'),
            TextEvent::Edit {
                key: Edit::Left,
                extend: true
            },
            TextEvent::Insert('1'),
            TextEvent::Edit {
                key: Edit::Enter,
                extend: false
            },
        ]
    );
}

#[test]
fn accent_can_be_cancelled_or_printed_literally() {
    let mut t = TextInput::new(Layout::LatinAmerican);
    let mut out = Vec::new();
    t.focus(true);
    for key in [0x2f, 0x2a, 0x04, 0x2f, 0x2c, 0x2f, 0x1b, 0x2a] {
        tap(&mut t, key, &mut out);
    }
    assert_eq!(
        out,
        [
            TextEvent::Insert('a'),
            TextEvent::Insert('\u{b4}'),
            TextEvent::Insert('\u{b4}'),
            TextEvent::Insert('x'),
            TextEvent::Edit {
                key: Edit::Backspace,
                extend: false
            },
        ]
    );
}

#[test]
fn ctrl_a_is_a_selection_command_not_text_or_altgr() {
    let mut t = TextInput::new(Layout::LatinAmerican);
    let mut out = Vec::new();
    t.focus(true);
    t.key(0xe0, true, |e| out.push(e));
    tap(&mut t, 4, &mut out);
    t.key(0xe6, true, |e| out.push(e));
    tap(&mut t, 4, &mut out);
    assert_eq!(
        out,
        [TextEvent::Edit {
            key: Edit::SelectAll,
            extend: false
        }]
    );
}
