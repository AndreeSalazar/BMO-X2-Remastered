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
    track: u32,
}

#[derive(Clone, Copy)]
#[repr(u32)]
pub enum Track {
    Effects = 0,
    Secondary = 1,
}

impl Track {
    fn index(self) -> usize {
        self as usize
    }
}

#[repr(C)]
#[derive(Clone, Copy)]
struct TrackState {
    gain: u32,
    target: u32,
    peak: u32,
}

#[repr(C)]
pub struct Mixer {
    voices: [Voice; VOICES],
    clipped: u32,
    tracks: [TrackState; 2],
    master_percent: u32,
    limiter_enabled: u32,
    limiter_gain: u32,
    limited_frames: u32,
}

impl Default for Mixer {
    fn default() -> Self {
        Self {
            voices: [Voice::default(); VOICES],
            clipped: 0,
            tracks: [TrackState::default(); 2],
            master_percent: 100,
            limiter_enabled: 0,
            limiter_gain: 65_536,
            limited_frames: 0,
        }
    }
}

impl Default for TrackState {
    fn default() -> Self {
        Self {
            gain: 256,
            target: 256,
            peak: 0,
        }
    }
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

    pub fn route(&mut self, channel: usize, track: Track) {
        if let Some(voice) = self.voices.get_mut(channel) {
            voice.track = track as u32;
        }
    }

    /// Ganancia 0..256. Fuera de rango no altera el control.
    pub fn track_gain(&mut self, track: Track, gain: u32) -> bool {
        if gain > 256 {
            return false;
        }
        let Some(state) = self.tracks.get_mut(track.index()) else {
            return false;
        };
        state.target = gain;
        true
    }

    /// Ganancia maestra al final de los buses. El pico de cada pista no cambia.
    pub fn master_gain(&mut self, percent: u32) -> bool {
        if percent > 500 {
            return false;
        }
        self.master_percent = percent;
        true
    }

    /// Limitador de muestras enlazado en stereo, sin anticipacion.
    pub fn limiter(&mut self, enabled: bool) {
        self.limiter_enabled = enabled as u32;
        self.limiter_gain = 65_536;
        self.limited_frames = 0;
    }

    pub fn limited_frames(&self) -> u32 {
        self.limited_frames
    }

    /// Pico del bloque mas reciente, con ganancia propia y antes del maestro.
    pub fn track_peak(&self, track: Track) -> u32 {
        self.tracks.get(track.index()).map_or(0, |s| s.peak)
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
        for state in &mut self.tracks {
            state.peak = 0;
        }
        for frame in out.chunks_mut(2) {
            let [left, right] = frame else {
                frame.fill(0);
                break;
            };
            let mut tracks = [[0_i32; 2]; 2];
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
                if let Some(stereo) = tracks.get_mut(v.track as usize) {
                    let [l, r] = stereo;
                    *l += sample * v.left as i32 / 256;
                    *r += sample * v.right as i32 / 256;
                }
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
            let mut l = 0;
            let mut r = 0;
            for ([a, b], state) in tracks.into_iter().zip(&mut self.tracks) {
                let a = a * state.gain as i32 / 256;
                let b = b * state.gain as i32 / 256;
                state.peak = state.peak.max(a.unsigned_abs()).max(b.unsigned_abs());
                l += a;
                r += b;
                state.gain = approach(state.gain, state.target);
            }
            let mut l = l * self.master_percent as i32 / 100;
            let mut r = r * self.master_percent as i32 / 100;
            if self.limiter_enabled != 0 {
                let peak = l.unsigned_abs().max(r.unsigned_abs());
                const UNITY: u32 = 65_536;
                const CEILING: u32 = 32_760;
                let wanted = if peak > CEILING {
                    (CEILING * UNITY) / peak
                } else {
                    UNITY
                };
                // Ataque instantaneo; soltar a paso fijo sin cambiar el paneo.
                self.limiter_gain = wanted.min(self.limiter_gain + 64);
                if peak != 0 && self.limiter_gain < UNITY {
                    self.limited_frames = self.limited_frames.saturating_add(1);
                    l = (i64::from(l) * i64::from(self.limiter_gain) / i64::from(UNITY)) as i32;
                    r = (i64::from(r) * i64::from(self.limiter_gain) / i64::from(UNITY)) as i32;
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
    fn master_boost_is_bounded_and_only_clips_the_final_output() {
        let bank = dmx(140, 48000);
        let mut m = Mixer::default();
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        assert!(m.master_gain(500));
        assert!(!m.master_gain(501));
        let mut out = [0; 8];
        m.render(&bank, &mut out);
        assert_eq!(out, [15360, 0, 15360, 0, 15360, 0, 15360, 0]);
        assert_eq!(m.track_peak(Track::Effects), 3072);
        let bank = dmx(255, 48000);
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        m.render(&bank, &mut out);
        assert_eq!(out, [32767, 0, 32767, 0, 32767, 0, 32767, 0]);
        assert_eq!(m.clipped(), 4);
        assert!(m.master_gain(0));
        m.render(&bank, &mut out);
        assert_eq!(out, [0; 8]);
    }

    #[test]
    fn limiter_holds_the_ceiling_and_releases_without_changing_stereo() {
        let bank = dmx(255, 48000);
        let mut m = Mixer::default();
        m.limiter(true);
        assert!(m.master_gain(500));
        assert!(m.play(0, &bank, 0, bank.len(), 127, 0));
        assert!(m.play(1, &bank, 0, bank.len(), 63, 254));
        let mut out = [0; 8];
        m.render(&bank, &mut out);
        assert!(out[0] > 32000 && out[0] <= 32760);
        assert!(out[1] > 15000 && out[1] < 17000);
        assert_eq!(m.clipped(), 0);
        assert_eq!(m.limited_frames(), 4);
        let held = m.limiter_gain;
        m.stop(0);
        m.stop(1);
        m.render(&bank, &mut out);
        assert_eq!(out, [0; 8]);
        assert_eq!(m.limiter_gain, held + 4 * 64);
        assert_eq!(m.limited_frames(), 4);
    }

    #[test]
    fn two_tracks_mute_independently_without_stopping_voices() {
        let bank = dmx(255, 48000);
        let mut m = Mixer::default();
        assert!(m.play(0, &bank, 0, 512, 127, 0));
        assert!(m.play(1, &bank, 0, 512, 127, 254));
        m.route(1, Track::Secondary);
        let mut small = [0; 8];
        m.render(&bank, &mut small);
        assert_eq!(small, [32512; 8]);
        assert_eq!(m.track_peak(Track::Effects), 32512);
        assert_eq!(m.track_peak(Track::Secondary), 32512);
        assert!(!m.track_gain(Track::Effects, 257));
        assert!(m.track_gain(Track::Effects, 0));
        let mut ramp = [0; 256];
        m.render(&bank, &mut ramp);
        m.render(&bank, &mut small);
        assert_eq!(small, [0, 32512, 0, 32512, 0, 32512, 0, 32512]);
        assert_eq!(m.track_peak(Track::Effects), 0);
        assert_eq!(m.track_peak(Track::Secondary), 32512);
        assert!(m.voice(0).is_some());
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
