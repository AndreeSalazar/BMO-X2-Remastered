//! Dos extremos sin superficie compartida. El receptor solo confirma al final.
#![no_std]
#[allow(dead_code)]
#[path = "../../input/call.rs"]
mod call;
mod tile;
use call::{expect, request};

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(mut token: u64, finish: u64, launch: u64, cpu: u64) -> ! {
    let producer = match (launch, cpu) {
        (2, 2) | (3, 4) => true,
        (2, 4) | (3, 2) => false,
        _ => fail(),
    };
    if launch == 3 {
        expect(request(token - 0x40000, 4, 0, 1), -2);
        expect(request(finish - 0x40000, 3, 0, 1), -2);
    }
    let mut digest = 0;
    for i in 0..256 {
        if producer && launch == 2 && i == 128 {
            request(token, 4, 0, 1);
            fail()
        }
        let pixel = tile::packet(launch, i);
        let receipt = !i;
        let word = if producer { pixel } else { receipt };
        let sent = request(token, 1, word, 1);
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
        if got.0 != 0 || got.1 != (if producer { receipt } else { pixel }) {
            fail()
        }
        digest = tile::fold(digest, if producer { pixel } else { got.1 });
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
