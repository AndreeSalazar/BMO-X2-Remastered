//! Ciudad original en capas. Coordenadas enteras y semilla fija.
use super::Canvas;

fn mix(a: u32, b: u32, t: i32) -> u32 {
    let f = t.clamp(0, 256) as u32;
    let channel = |k: u32| ((((a >> k) & 255) * (256 - f) + ((b >> k) & 255) * f) >> 8) << k;
    channel(16) | channel(8) | channel(0)
}

fn noise(x: i32) -> i32 {
    let n = (x as u32).wrapping_mul(0x9e3779b9).rotate_left(17);
    ((n ^ n.rotate_left(11)).wrapping_mul(0x85ebca6b) >> 16) as i32
}

pub(super) fn draw(c: &mut Canvas<'_>, scroll: i32) {
    let sun = 426 - scroll / 16;
    for y in 44.max(c.top)..544.min(c.bottom) {
        let sky = if y < 238 {
            mix(0x101134, 0x422679, (y - 44) * 256 / 194)
        } else {
            mix(0x422679, 0xf45d95, (y - 238) * 256 / 162)
        };
        let dy = y - 255;
        let start = (y - c.top) as usize * c.stride;
        let row = &mut c.data[start..][..(c.right - c.left) as usize];
        for (x, pixel) in row.iter_mut().enumerate() {
            let dx = x as i32 + c.left - sun;
            let d = dx * dx + dy * dy;
            let corona = 220 * 220 - d;
            let mut color = mix(sky, 0xe45693, corona / 460);
            if d <= 107 * 107 && (dy < 0 || dy % 14 > dy / 13) {
                color = mix(0xffdf85, 0xff488b, (dy + 107) * 256 / 214);
            }
            *pixel = color;
        }
    }
    for i in 0..160 {
        let x = (noise(i) - scroll / 24).rem_euclid(800);
        let y = 53 + noise(i + 150) % 226;
        if (x - sun) * (x - sun) + (y - 255) * (y - 255) < 117 * 117 {
            continue;
        }
        let t = if i % 15 == 0 { 2 } else { 0 };
        let color = if t > 0 { 0x9cf9ff } else { 0x938aca };
        c.rect(x - t, y, 2 * t + 1, 1, color);
        c.rect(x, y - t, 1, 2 * t + 1, color);
    }
    for (x, y, n) in [(127, 173, 24), (630, 124, 37), (656, 128, 12)] {
        for j in 0..n {
            c.rect(
                x + j * 2 - scroll / 20,
                y - j,
                3,
                1,
                mix(0xbefdf8, 0x413575, 256 * j / n),
            );
        }
    }
    // Fachadas. La ciudad se desplaza mas deprisa que el sol.
    for layer in 0..3 {
        let travel = scroll / (11 - 3 * layer);
        let step = 17 + layer * 13;
        for i in 0..75 {
            let x = i * step - travel - 55;
            if x + step < c.left || x >= c.right {
                continue;
            }
            let seed = noise(i + layer * 313);
            let height = 25 + seed % 76 + ((x - sun).abs().min(400) * layer * seed % 82000) / 650;
            let top = 405 - height;
            let fill = [0x583574, 0x292252, 0x101332][layer as usize];
            let edge = [0xb55091, 0x714182, 0x373564][layer as usize];
            c.rect(x, top, step + 1, height, fill);
            c.rect(x + 2, top - 5, step / 2, 6, fill);
            c.rect(x, top, 2, height, edge);
            if seed % 4 == 0 {
                c.rect(x + 7, top - 29, 2, 25, fill);
                c.rect(x + 7, top - 30, 2, 3, 0xff658d);
                c.rect(x + 5, top + 4, step - 9, 2, 0x57dbfa);
            }
            for j in 0..(height - 10) / 7 {
                let lit = noise(i * 120 + j + layer);
                for k in 0..(step - 6) / 6 {
                    if lit >> (k * 2) & 3 == 0 {
                        let light = if j % 5 == 0 { 0xff7c9f } else { 0x6798dd };
                        c.rect(
                            x + 5 + 6 * k,
                            top + 9 + j * 7,
                            3,
                            2,
                            mix(fill, light, 75 + layer * 52),
                        );
                    }
                }
            }
        }
    }
    // Luz reflejada en el agua. Cada linea conserva su propia fase.
    for y in 405.max(c.top)..544.min(c.bottom) {
        let depth = y - 405;
        let water = mix(0x302959, 0x0b102d, depth * 2);
        c.rect(0, y, 800, 1, water);
        let glint = noise(y) % 130;
        let span = 174 - depth / 2;
        if glint > 43 {
            c.rect(
                sun - span + glint / 2,
                y,
                span + glint,
                1,
                mix(water, 0xf5609e, 182 - depth),
            );
        }
        for j in 0..18 {
            let seed = noise(y * 68 + j);
            let x = (seed - scroll / 4).rem_euclid(840) - 35;
            let bright = if (x - sun).abs() < 125 {
                0xff9e84
            } else {
                0x4bcdea
            };
            c.rect(x, y, 4 + seed % 32, 1, mix(water, bright, seed % 112));
        }
    }
    // Mirador y monitor. La cara usa la misma matriz que el indicador superior.
    c.rect(0, 506, 800, 38, 0x090d24);
    c.rect(0, 506, 800, 2, 0x68528f);
    for i in 0..13 {
        let x = i * 84 - scroll.rem_euclid(84);
        c.rect(x, 459, 5, 48, 0x0b0c26);
    }
    c.rect(0, 458, 800, 6, 0x0b0c26);
    c.rect(0, 458, 800, 1, 0x796394);
    let x = 151 - scroll;
    c.rect(x + 14, 489, 12, 18, 0x192749);
    c.rect(x + 62, 489, 12, 18, 0x192749);
    c.rect(x + 38, 414, 4, 24, 0x101633);
    c.rect(x + 34, 409, 12, 9, 0x52fbe1);
    c.rect(x - 4, 435, 97, 58, 0x0a0d27);
    c.rect(x, 430, 89, 67, 0x0a0d27);
    c.rect(x, 434, 89, 59, 0x27436a);
    c.rect(x, 434, 89, 3, 0xa6a8ff);
    c.rect(x + 5, 438, 76, 50, 0x09192d);
    c.face(x + 19, 443, 4);
    c.rect(x + 84, 443, 3, 18, 0x9066c0);
    c.rect(x + 84, 481, 3, 3, 0xff6690);
}
