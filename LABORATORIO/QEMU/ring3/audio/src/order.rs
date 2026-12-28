//! Palabra versionada entre un productor y un mezclador. Sin punteros.
use crate::mixer::{Mixer, Track, VOICES};

#[derive(Clone, Copy)]
pub struct VoiceOrder {
    pub asset: u16,
    pub generation: u16,
    pub channel: u8,
    pub volume: u8,
    pub pan: u8,
    pub track: Track,
}

impl VoiceOrder {
    pub fn pack(self) -> Option<u64> {
        if self.generation == 0
            || self.channel as usize >= VOICES
            || self.volume > 127
            || self.pan > 254
        {
            return None;
        }
        Some(u64::from_le_bytes([
            self.asset as u8,
            (self.asset >> 8) as u8,
            self.generation as u8,
            (self.generation >> 8) as u8,
            self.channel,
            self.volume,
            self.pan,
            0x10 | self.track as u8,
        ]))
    }

    pub fn read(word: u64, active_generation: u16) -> Option<Self> {
        let [a, b, g, h, channel, volume, pan, flags] = word.to_le_bytes();
        let generation = u16::from_le_bytes([g, h]);
        let track = match flags {
            0x10 => Track::Effects,
            0x11 => Track::Secondary,
            _ => return None,
        };
        if generation == 0
            || generation != active_generation
            || channel as usize >= VOICES
            || volume > 127
            || pan > 254
        {
            return None;
        }
        Some(Self {
            asset: u16::from_le_bytes([a, b]),
            generation,
            channel,
            volume,
            pan,
            track,
        })
    }

    /// La tabla de titulos permitidos es propiedad del receptor.
    pub fn play(self, mixer: &mut Mixer, bank: &[u8], offset: usize, bytes: usize) -> bool {
        if !mixer.play(
            self.channel as usize,
            bank,
            offset,
            bytes,
            self.volume.into(),
            self.pan.into(),
        ) {
            return false;
        }
        mixer.route(self.channel as usize, self.track);
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wire_and_generation() {
        let first = VoiceOrder {
            asset: 1024,
            generation: 7,
            channel: 2,
            volume: 90,
            pan: 127,
            track: Track::Secondary,
        };
        let word = first.pack().unwrap();
        assert_eq!(word.to_le_bytes(), [0, 4, 7, 0, 2, 90, 127, 17]);
        assert_eq!(VoiceOrder::read(word, 7).unwrap().asset, 1024);
        assert!(VoiceOrder::read(word, 8).is_none());
        assert!(VoiceOrder::read(word ^ (1 << 59), 7).is_none());
        assert!(VoiceOrder::read(word | (16 << 32), 7).is_none());
        assert!(VoiceOrder::read(word | (128 << 40), 7).is_none());
        assert!(VoiceOrder::read(word | (128 << 48), 7).is_none());
        assert!(VoiceOrder::read(0, 0).is_none());
    }
}
