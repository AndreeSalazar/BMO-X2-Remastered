//! Fixed 8x4 XRGB loan protocol. No handles, addresses or allocation.
#![forbid(unsafe_code)]
#[inline]
pub fn command(previous: u8) -> u64 {
    if previous == 0 { 1 } else { 2 }
}
#[inline]
pub fn next_sequence(cmd: u64, previous: u64) -> Option<u64> {
    if cmd == 1 && previous == 0 || cmd == 2 && (1..255).contains(&previous) {
        Some(previous + 1)
    } else {
        None
    }
}
#[inline]
pub fn valid_receipt(previous: u8, received: u64) -> bool {
    received != 0 && received <= 255 && received == u64::from(previous) + 1
}
#[inline]
pub fn rgb24(pixel: u32) -> [u8; 3] {
    let [b, g, r, _] = pixel.to_le_bytes();
    [b, g, r]
}
#[inline]
pub fn pixel(reply: u64, n: u64, j: u64) -> u32 {
    let (base, dx, dy) = if reply & 15 == 0 {
        (0x184285 + n * 0x90000, 0x40009, 0xd00)
    } else {
        (0x5b3290 + n * 0x700, 0xd0000, 0x30a)
    };
    let color = base + (j & 7) * dx + (j >> 3) * dy;
    (color & 0xffffff) as u32
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn every_sequence_and_opcode() {
        for prev in 0..=255u8 {
            for cmd in [0, 1, 2, 3, 0xffff, u64::MAX] {
                let expected = ((prev == 0 && cmd == 1) || (prev > 0 && prev < 255 && cmd == 2))
                    .then_some(u64::from(prev) + 1);
                assert_eq!(next_sequence(cmd, u64::from(prev)), expected);
            }
            assert_eq!(command(prev), if prev == 0 { 1 } else { 2 });
            for received in 0..=256 {
                assert_eq!(
                    valid_receipt(prev, received),
                    prev < 255 && received == u64::from(prev) + 1
                );
            }
            assert!(!valid_receipt(prev, u64::MAX));
        }
        assert_eq!(next_sequence(2, u64::MAX), None);
    }
    #[test]
    fn xrgb_padding_is_not_authority() {
        for a in 0..=255u32 {
            assert_eq!(rgb24(a << 24 | 0x00ab1234), [0x34, 0x12, 0xab]);
        }
    }
    #[test]
    fn private_producers_are_distinct() {
        for seq in 1..=255 {
            for j in 0..32 {
                let a = pixel(0x10020, seq, j);
                let b = pixel(0x10021, seq, j);
                assert!(a <= 0xffffff && b <= 0xffffff);
                assert_ne!(a, b);
            }
        }
        assert_eq!(pixel(0x10020, 1, 0), 0x214285);
        assert_eq!(pixel(0x10021, 1, 0), 0x5b3990);
    }
}
