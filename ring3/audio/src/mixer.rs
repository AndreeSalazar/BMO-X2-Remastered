//! Voces sobre offsets de un banco inmutable. No conserva punteros ni asigna.
pub const VOICES: usize = 16;
const RATE: u32 = 48_000;
const GAIN_RAMP_STEP: u32 = 2;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Voice {
    offset: u32,
    count: u32,
    cursor: u32,
    phase: u32,
    rate: u32,
    left: u32,
    right: u32,
    target_left: u32,
    target_right: u32,
}

#[repr(C)]
#[derive(Default)]
pub struct Mixer {
    voices: [Voice; VOICES],
    clipped: u32,
}

#[derive(Clone, Copy)]
pub struct VoiceMeta {
    pub left: u32,
    pub right: u32,
    pub count: u32,
    pub rate: u32,
}

fn gains(volume: u32, pan: u32) -> Option<(u32, u32)> {
    if volume > 127 || pan > 254 {
        return None;
    }
    Some((
        volume * (254 - pan) * 256 / (127 * 254),
        volume * pan * 256 / (127 * 254),
    ))
}

fn approach(gain: u32, target: u32) -> u32 {
    if gain < target {
        (gain + GAIN_RAMP_STEP).min(target)
    } else {
        gain.saturating_sub(GAIN_RAMP_STEP).max(target)
    }
}

impl Mixer {
    /// Admite un sonido DMX mono de 8 bits. El banco debe seguir siendo el mismo
    /// hasta detener la voz. El estado guarda solo offsets y longitudes.
    pub fn play(
        &mut self,
        channel: usize,
        bank: &[u8],
        offset: usize,
        size: usize,
        volume: u32,
        pan: u32,
    ) -> bool {
        let Some(voice) = self.voices.get_mut(channel) else {
            return false;
        };
        let Some((left, right)) = gains(volume, pan) else {
            return false;
        };
        let Some(lump) = bank.get(offset..offset.saturating_add(size)) else {
            return false;
        };
        let [3, 0, lo, hi, a, b, c, d, ..] = *lump else {
            return false;
        };
        let rate = u32::from(u16::from_le_bytes([lo, hi]));
        let declared = u32::from_le_bytes([a, b, c, d]);
        if !(8_000..=RATE).contains(&rate) || declared <= 48 || declared as usize > size - 8 {
            return false;
        }
        let Ok(offset) = u32::try_from(offset.saturating_add(24)) else {
            return false;
        };
        *voice = Voice {
            offset,
            count: declared - 32,
            rate,
            left,
            right,
            target_left: left,
            target_right: right,
            ..Voice::default()
        };
        true
    }

    pub fn voice(&self, channel: usize) -> Option<VoiceMeta> {
        let v = self.voices.get(channel)?;
        (v.count != 0).then_some(VoiceMeta {
            left: v.left,
            right: v.right,
            count: v.count,
            rate: v.rate,
        })
    }

    pub fn gain(&mut self, channel: usize, volume: u32, pan: u32) {
        if let (Some(v), Some((left, right))) = (self.voices.get_mut(channel), gains(volume, pan)) {
            v.target_left = left;
            v.target_right = right;
        }
    }

    pub fn stop(&mut self, channel: usize) {
        if let Some(v) = self.voices.get_mut(channel) {
            v.count = 0;
        }
    }

    pub fn clipped(&self) -> u32 {
        self.clipped
    }

    /// Intercalado S16 stereo, suma ancha y una sola saturacion al final.
    pub fn render(&mut self, bank: &[u8], out: &mut [i16]) {
        for frame in out.chunks_mut(2) {
            let [left, right] = frame else {
                frame.fill(0);
                break;
            };
            let mut l = 0;
            let mut r = 0;
            for v in &mut self.voices {
                if v.count == 0 {
                    continue;
                }
                let start = v.offset as usize;
                let Some(pcm) = bank.get(start..start.saturating_add(v.count as usize)) else {
                    v.count = 0;
                    continue;
                };
                let cursor = v.cursor as usize;
                let Some(&a) = pcm.get(cursor) else {
                    v.count = 0;
                    continue;
                };
                let b = i32::from(pcm.get(cursor + 1).copied().unwrap_or(a));
                let a = i32::from(a);
                let sample = (a - 128) * 256 + (b - a) * v.phase as i32 * 2 / 375;
                l += sample * v.left as i32 / 256;
                r += sample * v.right as i32 / 256;
                v.left = approach(v.left, v.target_left);
                v.right = approach(v.right, v.target_right);
                v.phase += v.rate;
                if v.phase >= RATE {
                    v.phase -= RATE;
                    v.cursor += 1;
                    if v.cursor == v.count {
                        v.count = 0;
                    }
                }
            }
            *left = self.limit(l);
            *right = self.limit(r);
        }
    }

    fn limit(&mut self, value: i32) -> i16 {
        let clipped = value.clamp(i16::MIN as i32, i16::MAX as i32);
        if clipped != value {
            self.clipped = self.clipped.saturating_add(1);
        }
        clipped as i16
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dmx(value: u8, hz: u16) -> [u8; 512] {
        let mut d = [value; 512];
        d[..8].copy_from_slice(&[3, 0, hz as u8, (hz >> 8) as u8, 248, 1, 0, 0]);
        d
    }

    #[test]
    fn bounded_bank_and_stale_range() {
        let bank = dmx(255, 48000);
        let mut m = Mixer::default();
        assert!(!m.play(VOICES, &bank, 0, 512, 127, 0));
        assert!(!m.play(0, &bank, usize::MAX, 512, 127, 0));
        assert!(!m.play(0, &bank, 0, 511, 127, 0));
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        let mut out = [1; 8];
        m.render(&bank[..100], &mut out);
        assert_eq!(out, [0; 8]);
        assert!(m.voice(0).is_none());
    }

    #[test]
    fn interpolates_sums_and_clips_once() {
        let mut bank = dmx(255, 12000);
        bank[24] = 0;
        let mut m = Mixer::default();
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        let mut out = [0; 10];
        m.render(&bank, &mut out);
        assert_eq!((out[0], out[2], out[8]), (-32768, -16448, 32512));
        assert!(m.play(1, &bank, 0, 512, 127, 0));
        m.render(&bank, &mut out);
        assert_eq!(out, [-256, 0, 16064, 0, 32384, 0, 32767, 0, 32767, 0]);
        assert_eq!(m.clipped(), 2);
    }

    #[test]
    fn pan_change_is_continuous_across_blocks() {
        let bank = dmx(255, 48000);
        let mut m = Mixer::default();
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        m.gain(0, 127, 254);
        let mut first = [0; 96];
        let mut second = [0; 192];
        m.render(&bank, &mut first);
        m.render(&bank, &mut second);
        assert_eq!((first[0], first[1]), (32512, 0));
        assert_eq!(second[0], first[94] - 254);
        assert_eq!(second[1], first[95] + 254);
        assert_eq!((second[190], second[191]), (0, 32512));
    }
}
