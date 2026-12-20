//! Atlas local, generado en el host. No contiene un interprete de fuentes.
const ATLAS: &[u8; 2970] = include_bytes!(env!("BMO_TEXT_ATLAS"));
const EXT: &[u16; 28] = &[
    225,233,237,243,250,193,201,205,211,218,241,209,252,220,228,235,239,246,196,
    203,207,214,161,191,168,180,176,8364,
];
pub const TITLE_SHADES: [u32; 4] = [0x191529,0x595a6a,0x989eaa,0xd8e3eb];

pub fn row(code: u16, y: usize) -> u32 {
    let n = if (32..127).contains(&code) {
        (code-32) as usize
    } else if let Some(i) = EXT.iter().position(|&v| v == code) {
        95+i
    } else {
        31
    };
    let bit = y*9;
    let i = n*22+(bit>>3);
    let Some([a,b,c]) = ATLAS.get(i..i+3) else { return 0 };
    let low = u32::from_le_bytes([*a,*b,*c,0]);
    (low >> (bit & 7)) & 511
}

pub fn title(y: usize, x: usize) -> usize {
    let cell = y*48+x;
    ((ATLAS.get(2706+cell/4).copied().unwrap_or(0) >> (2*(cell & 3))) & 3) as usize
}
