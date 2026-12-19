//! Encendido del monitor. Solo enteros, sin reloj, heap ni acceso a video.
use super::{BLOCK, BLOCKS, Canvas, Desktop, HEIGHT, ICE, MINT, WIDTH};

pub const FRAMES: usize = 64;
const PINK: u32 = 0xff508d;

pub fn accept(
    index: usize,
    tile: &[u32; BLOCK * BLOCK],
    frame: &mut [u32; WIDTH * HEIGHT],
) -> bool {
    if index >= BLOCKS {
        return false;
    }
    let x = index % (WIDTH / BLOCK) * BLOCK;
    let y = index / (WIDTH / BLOCK) * BLOCK;
    let rows = BLOCK.min(HEIGHT - y);
    for j in 0..rows {
        let offset = (y + j) * WIDTH + x;
        frame[offset..offset + BLOCK].copy_from_slice(&tile[j * BLOCK..(j + 1) * BLOCK]);
    }
    tile[rows * BLOCK..].iter().all(|&p| p == 0)
}

// Al abrir el iris, reconstruir cada bloque una sola vez en la misma reserva.
// El borde brillante se escribe solo sobre bloques aun pendientes.
pub fn expose(
    step: usize,
    desk: &Desktop,
    tile: &mut [u32; BLOCK * BLOCK],
    frame: &mut [u32; WIDTH * HEIGHT],
) -> bool {
    if step >= FRAMES {
        return false;
    }
    if step < 44 {
        let mut canvas = Canvas {
            data: frame,
            stride: WIDTH,
            left: 0,
            top: 0,
            right: WIDTH as i32,
            bottom: HEIGHT as i32,
        };
        pulse(&mut canvas, step as i32);
        return true;
    }
    for i in 0..BLOCKS {
        let x = i % 25;
        let y = i / 25;
        let distance = (x.abs_diff(12) + y.abs_diff(9)) * 19 / 21;
        if distance + 44 == step {
            if desk.render_block(i, tile).is_err() || !accept(i, tile, frame) {
                return false;
            }
        } else if distance + 43 == step {
            for row in y * 32..HEIGHT.min(y * 32 + 32) {
                let start = row * WIDTH + x * 32;
                frame[start..start + 32].fill(if row % 5 == 0 { MINT } else { 0x175775 });
            }
        }
    }
    true
}

fn pulse(c: &mut Canvas<'_>, t: i32) {
    let rise = (t - 3).clamp(0, 17);
    let radius = rise * 9;
    let horizon = 452;
    for y in 0..600 {
        let light = (y * rise / 17) as u32;
        c.rect(
            0,
            y,
            800,
            1,
            0x06081a + (light * light / 1500) * 0x010000 + (light / 12) * 0x100 + light / 3,
        );
    }
    // Estrellas en perspectiva, con destellos de tres colores.
    for i in 0..110 {
        let z = (i * 73 + t * 5) % 137;
        let x = 400 + (i * 67 % 91 - 45) * z / 12;
        let y = 236 + (i * 59 % 79 - 39) * z / 16;
        let size = 1 + z / 60;
        let ink = [MINT, 0xa589ef, 0x5877b1][(i % 3) as usize];
        c.rect(x - size, y, 2 * size, 1, ink);
        c.rect(x, y - size, 1, 2 * size, ink);
    }
    for i in 0..4 {
        let x = 830 - (i * 253 + t * 13) % 1031;
        for j in 0..34 {
            c.rect(
                x + j * 2,
                44 + i * 37 + (t * 6) % 269 - j,
                2,
                1,
                0xd0fafa - j as u32 * 0x050504,
            );
        }
    }
    // Disco estriado. Simetria en el eje horizontal sin funciones flotantes.
    let mut half = 0;
    for dy in (0..=radius).rev() {
        while half * half + dy * dy < radius * radius {
            half += 1;
        }
        for j in [dy, -dy] {
            if j <= 0 || j % 13 > j / 19 {
                let color = 0xff489a + ((154 - j) as u32 / 2) * 0x100;
                c.rect(400 - half, 240 + j, half * 2, 1, color);
            }
        }
    }
    // Torres en dos planos y malla que avanza hacia el espectador.
    for layer in 1..=2 {
        for i in 0..34 {
            let x = i * 28 - 64 + (i - 16) * layer * t / 15 + (layer - 1) * 13;
            let h = (i * 67 % 113 + (x - 400).abs() / 2) * rise / (17 * layer);
            let y = horizon - h;
            c.rect(x, y, 38, h, if layer == 1 { 0x372661 } else { 0x0b0c26 });
            c.rect(x, y, 2, h, 0x73468c);
            if h > 70 && i % 3 == 0 {
                c.rect(x + 8, y - 29, 2, 29, 0x361956);
                c.rect(x + 7, y - 30, 4, 3, PINK);
                c.rect(x, y, 29, 2, MINT);
            }
            for j in 0..h / 9 {
                let seed = i * 333 + j * 17 + j * j;
                if seed % 3 != 0 {
                    c.rect(
                        x + 6,
                        y + 3 + j * 9,
                        5,
                        3,
                        if seed % 5 == 0 { PINK } else { 0x5462c3 },
                    );
                }
                c.rect(
                    x + 15,
                    y + 3 + j * 9,
                    5,
                    3,
                    if seed % 7 == 0 { 0x47beef } else { 0x373471 },
                );
            }
        }
    }
    for y in 0..148 {
        c.rect(
            0,
            horizon + y,
            800,
            1,
            0x090a22 + (900 / (y + 12) as u32) * 0x010002,
        );
    }
    for y in 0..148 {
        for i in -11..=11 {
            c.rect(400 + i * (y + 42) / 2, horizon + y, 2, 1, 0x39266a);
        }
    }
    for i in 0..10 {
        let a = (i * 12 + t * 2) % 120;
        c.rect(0, horizon + a * a / 96, 800, 2, 0x69326f);
    }
    c.rect(0, horizon, 800, 2, PINK);
    // Tubo que se enciende desde una linea de barrido. El rostro parpadea.
    let w = ((t + 1) * 22).min(108);
    let h = ((t - 5) * 12).clamp(2, 90);
    for i in (0..6).rev() {
        let ink = [0x09112c, MINT, 0x38c6c8, 0x196185, 0x251853, 0x512688][i as usize];
        c.rect(
            400 - w - 2 * i,
            240 - h - 2 * i,
            2 * w + 4 * i,
            2 * h + 4 * i,
            ink,
        );
    }
    if t >= 13 {
        c.face(328, 180, 12);
        if (28..=29).contains(&t) {
            c.rect(345, 216, 110, 20, 0x09112c);
        }
        c.rect(308, 166 + (t * 7) % 145, 184, 2, 0x249198);
    }
    if t >= 16 {
        let k = (t - 15).min(8);
        let x = 400 - 47 * k / 2;
        c.rect(x - 20, 366, 47 * k + 40, 68, 0x09091e);
        c.text(x + 3, 375, k, "BMO-X2_R", PINK);
        c.text(x - 2, 371, k, "BMO-X2_R", MINT);
        c.text(x, 372, k, "BMO-X2_R", ICE);
    }
}
