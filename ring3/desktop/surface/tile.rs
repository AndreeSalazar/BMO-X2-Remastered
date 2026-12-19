//! Muestra 16 x 16 de la barra, origen (18,8), paso 2 en ambos ejes.
//! Paquete escalar. Nunca transporta una direccion.
#![forbid(unsafe_code)]

#[inline(always)]
pub fn packet(launch: u64, i: u64) -> u64 {
    let x = i & 15;
    let y = i >> 4;
    let rim = ((y == 2 || y == 11) && (4..12).contains(&x))
        || ((y == 3 || y == 10) && (x == 3 || x == 12))
        || ((4..10).contains(&y) && (x == 2 || x == 13));
    let eyes = (y == 5 || y == 6) && (x == 5 || x == 6 || x == 9 || x == 10);
    let mouth = (y == 8 && (x == 6 || x == 9)) || (y == 9 && (5..9).contains(&x));
    let rgb = if rim || eyes || mouth {
        0x55ffe0
    } else {
        0x0d1127
    };
    (launch << 32) | (i << 24) | rgb
}

#[inline(always)]
pub fn fold(previous: u64, word: u64) -> u64 {
    (previous ^ word).wrapping_mul(16777619)
}
