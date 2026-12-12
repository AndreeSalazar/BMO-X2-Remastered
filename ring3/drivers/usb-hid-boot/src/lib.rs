#![no_std]
#![forbid(unsafe_code)]

//! Decodifica informes de interfaz USB HID ya configurada en modo boot.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ReportError {
    Truncated,
    KeyboardStatus(u8),
    MouseDeltaOutOfRange,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct KeyboardReport {
    pub modifiers: u8,
    pub usages: [u8; 6],
}

impl KeyboardReport {
    pub fn decode(report: &[u8]) -> Result<Self, ReportError> {
        let [modifiers, _, a, b, c, d, e, f, ..] = *report else {
            return Err(ReportError::Truncated);
        };
        let usages = [a, b, c, d, e, f];
        if let Some(status) = usages.iter().copied().find(|value| (1..=3).contains(value)) {
            return Err(ReportError::KeyboardStatus(status));
        }
        Ok(Self { modifiers, usages })
    }

    pub fn key_down(&self, usage: u8) -> bool {
        match usage {
            0..=3 => false,
            0xe0..=0xe7 => self.modifiers & (1 << (usage - 0xe0)) != 0,
            _ => self.usages.contains(&usage),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct MouseReport {
    pub buttons: u8,
    pub dx: i8,
    pub dy: i8,
}

impl MouseReport {
    pub fn decode(report: &[u8]) -> Result<Self, ReportError> {
        let [buttons, dx, dy, ..] = *report else {
            return Err(ReportError::Truncated);
        };
        let dx = i8::from_ne_bytes([dx]);
        let dy = i8::from_ne_bytes([dy]);
        if dx == i8::MIN || dy == i8::MIN {
            return Err(ReportError::MouseDeltaOutOfRange);
        }
        Ok(Self {
            buttons: buttons & 0b111,
            dx,
            dy,
        })
    }
}

/// Una instancia por sesion de entrada. El transporte entrega informes completos.
#[derive(Default)]
pub struct InputState {
    keys: [u64; 4],
    buttons: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InputEvent {
    Key { usage: u8, down: bool },
    Button { index: u8, down: bool },
    Motion { dx: i8, dy: i8 },
}

impl InputState {
    pub fn keyboard(
        &mut self,
        bytes: &[u8],
        emit: impl FnMut(InputEvent),
    ) -> Result<(), ReportError> {
        let report = KeyboardReport::decode(bytes)?;
        let mut next = [0u64; 4];
        for usage in report.usages.into_iter().chain(0xe0..=0xe7) {
            if report.key_down(usage) {
                next[usize::from(usage / 64)] |= 1u64 << (usage % 64);
            }
        }
        self.update_keys(next, emit);
        Ok(())
    }

    fn update_keys(&mut self, next: [u64; 4], mut emit: impl FnMut(InputEvent)) {
        let old = core::mem::replace(&mut self.keys, next);
        // Liberar primero, luego aplicar modificadores antes de las teclas nuevas.
        for down in [false, true] {
            for usage in (0xe0..=0xe7).chain(4u8..0xe0).chain(0xe8..=0xff) {
                let word = usize::from(usage / 64);
                let mask = 1u64 << (usage % 64);
                if (old[word] ^ next[word]) & mask != 0 && (next[word] & mask != 0) == down {
                    emit(InputEvent::Key { usage, down });
                }
            }
        }
    }

    pub fn mouse(
        &mut self,
        bytes: &[u8],
        mut emit: impl FnMut(InputEvent),
    ) -> Result<(), ReportError> {
        let MouseReport { buttons, dx, dy } = MouseReport::decode(bytes)?;
        self.update_buttons(buttons, &mut emit);
        if dx != 0 || dy != 0 {
            emit(InputEvent::Motion { dx, dy });
        }
        Ok(())
    }

    fn update_buttons(&mut self, next: u8, mut emit: impl FnMut(InputEvent)) {
        let changed = core::mem::replace(&mut self.buttons, next) ^ next;
        for index in 0..3 {
            let bit = 1 << index;
            if changed & bit != 0 {
                emit(InputEvent::Button {
                    index,
                    down: next & bit != 0,
                });
            }
        }
    }

    pub fn disconnect_keyboard(&mut self, emit: impl FnMut(InputEvent)) {
        self.update_keys([0; 4], emit);
    }

    pub fn disconnect_mouse(&mut self, emit: impl FnMut(InputEvent)) {
        self.update_buttons(0, emit);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use InputEvent::*;

    #[test]
    fn keys_ignore_repetition_and_preserve_state_on_error() {
        let mut input = InputState::default();
        let mut events = [None; 4];
        let mut slot = events.iter_mut();
        let mut emit = |event| *slot.next().unwrap() = Some(event);
        input
            .keyboard(&[2, 0, 4, 4, 0, 0, 0, 0], &mut emit)
            .unwrap();
        input
            .keyboard(&[2, 0, 0, 4, 0, 0, 0, 0], &mut emit)
            .unwrap();
        assert!(
            input
                .keyboard(&[0, 0, 1, 0, 0, 0, 0, 0], &mut emit)
                .is_err()
        );
        input.disconnect_keyboard(&mut emit);
        input.disconnect_keyboard(&mut emit);
        assert_eq!(
            events,
            [
                Some(Key {
                    usage: 0xe1,
                    down: true
                }),
                Some(Key {
                    usage: 4,
                    down: true
                }),
                Some(Key {
                    usage: 0xe1,
                    down: false
                }),
                Some(Key {
                    usage: 4,
                    down: false
                })
            ]
        );
    }

    #[test]
    fn disconnects_are_independent_and_restart_is_clean() {
        let mut input = InputState::default();
        for _ in 0..2 {
            let mut events = [None; 6];
            let mut slot = events.iter_mut();
            let mut emit = |event| *slot.next().unwrap() = Some(event);
            input
                .keyboard(&[0, 0, 5, 0, 0, 0, 0, 0], &mut emit)
                .unwrap();
            input.mouse(&[1, 255, 3], &mut emit).unwrap();
            input.disconnect_keyboard(&mut emit);
            assert!(input.mouse(&[0, 128, 0], &mut emit).is_err());
            input.mouse(&[1, 1, 0], &mut emit).unwrap();
            input.disconnect_mouse(&mut emit);
            input.disconnect_mouse(&mut emit);
            assert_eq!(
                events,
                [
                    Some(Key {
                        usage: 5,
                        down: true
                    }),
                    Some(Button {
                        index: 0,
                        down: true
                    }),
                    Some(Motion { dx: -1, dy: 3 }),
                    Some(Key {
                        usage: 5,
                        down: false
                    }),
                    Some(Motion { dx: 1, dy: 0 }),
                    Some(Button {
                        index: 0,
                        down: false
                    })
                ]
            );
        }
    }

    #[test]
    fn keyboard_reports_usages_and_modifier_release() {
        let pressed = KeyboardReport::decode(&[0x02, 0, 5, 4, 0, 0, 0, 0, 0xff]).unwrap();
        let released = KeyboardReport::decode(&[0, 0, 4, 0, 0, 0, 0, 0]).unwrap();
        assert!(pressed.key_down(0xe1));
        assert!(pressed.key_down(5));
        assert!(released.key_down(4));
        assert!(!released.key_down(5));
        assert!(!released.key_down(0xe1));
        assert!(!released.key_down(0));
    }

    #[test]
    fn keyboard_rejects_short_reports_and_status_usages() {
        for size in 0..8 {
            assert_eq!(
                KeyboardReport::decode(&[0; 8][..size]),
                Err(ReportError::Truncated)
            );
        }
        for status in 1..=3 {
            assert_eq!(
                KeyboardReport::decode(&[0, 0, 4, 0, 0, status, 0, 0]),
                Err(ReportError::KeyboardStatus(status))
            );
        }
    }

    #[test]
    fn mouse_decodes_signed_deltas_and_three_buttons() {
        assert_eq!(
            MouseReport::decode(&[0xfd, 0xfd, 127, 0xff]),
            Ok(MouseReport {
                buttons: 5,
                dx: -3,
                dy: 127,
            })
        );
        assert_eq!(MouseReport::decode(&[1, 2]), Err(ReportError::Truncated));
        assert_eq!(
            MouseReport::decode(&[0, 0, 0x80]),
            Err(ReportError::MouseDeltaOutOfRange)
        );
    }
}
