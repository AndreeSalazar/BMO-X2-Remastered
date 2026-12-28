//! Dos intercambios de control por una pagina. Ningun puntero por IPC.
#![no_std]
#[allow(dead_code)]
#[path = "../../input/call.rs"]
mod call;
mod tile;
use call::{expect, request};

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(mut token: u64, finish: u64, launch: u64, cpu: u64) -> ! {
    let writer = match (launch, cpu) {
        (2, 2) | (3, 4) => true,
        (2, 4) | (3, 2) => false,
        _ => fail(),
    };
    let key = finish + 0x10000;
    if launch == 3 {
        expect(request(key - 0x40000, 5, 0, 1), -2);
    }
    expect(request(key, 7, 0, 1), -2);
    let mut digest = 0;
    for round in 0..2 {
        if (round == 0) == writer {
            if writer {
                expect(request(key, 5, 0, 1), 0);
                expect(request(key, 5, 0, 1), -2);
            } else {
                expect(request(key, 7, 0, 1), 0);
            }
            for i in 0..1024u64 {
                let pixel =
                    (tile::packet(launch, ((i >> 2) & 240) | ((i >> 1) & 15)) & 0xffffff) as u32;
                // La concesion vigente cubre exactamente 1024 u32 alineados.
                // Accesos volatiles para que se observen las faltas en QEMU.
                let p = (0x404000 + i * 4) as *mut u32;
                let actual = unsafe { p.read_volatile() };
                if writer {
                    if actual != 0 {
                        fail()
                    }
                    if i == 512 && launch == 2 {
                        request(token, 4, 0, 1);
                        fail()
                    }
                    unsafe { p.write_volatile(pixel) };
                } else if actual != pixel {
                    fail()
                }
                digest = tile::fold(digest, pixel as u64);
            }
            if writer {
                expect(request(key, 6, 0, 1), 0);
                expect(request(key, 5, 0, 1), -2);
            }
        } else if round == 0 {
            expect(request(key, 5, 0, 1), -2);
        }
        let sent = request(token, 1, digest, 1);
        if sent.0 == -2 && sent.1 == 0 {
            discard(finish)
        }
        expect(sent, 0);
        let ready = request(token, 25_000_000, 0, 0);
        if ready.0 == -2 && ready.1 == 0 {
            discard(finish)
        }
        if ready.0 != 0 || ready.1 != 1 {
            fail()
        }
        let got = request(token, 2, 0, 1);
        if got.0 != 0 || (round == 1 && got.1 != digest) {
            fail()
        }
        token += 256;
    }
    request(finish, 3, digest, 1);
    fail()
}

#[inline(always)]
fn discard(finish: u64) -> ! {
    request(finish, 3, 0, 1);
    fail()
}

#[inline(always)]
fn fail() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
