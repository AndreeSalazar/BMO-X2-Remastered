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

#[cfg(test)]
mod tests {
    use super::*;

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
