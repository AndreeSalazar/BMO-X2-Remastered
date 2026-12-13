#![no_std]
#[allow(dead_code)]
#[path = "../input/call.rs"]
mod call;
use call::{expect, request};

// Dos parejas sucesivas. Ningun permiso cruza la barrera de sesion.
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(channel: u64, finish: u64) -> ! {
    let other = channel ^ 6;
    let value = channel ^ 0x5a5a;
    let marker = 0x402000 as *mut u64;
    // Esta palabra pertenece a la pila privada de la instancia.
    unsafe {
        if marker.read_volatile() != 0 { fail() }
        marker.write_volatile(value);
    }
    expect(request(0, 1, 0, 1), -2);
    expect(request(other, 1, 0, 1), -2);
    expect(request(channel | (1 << 32), 1, 0, 1), -2);
    expect(request(channel, 1, 0, 0x100000001), -1);
    expect(request(channel, 4, 0, 1), -3);
    expect(request(channel, 0, 1, 0), -3);
    let mut proof = value;
    let mut token = channel;
    expect(request(channel ^ 0x40000, 1, value, 1), -2);
    for generation in 0..64 {
        let word = message(token, generation);
        let sent = request(token, 1, word, 1);
        if sent.0 == -2 && sent.1 == 0 { cancel(token, finish, proof) }
        expect(sent, 0);
        if generation == 0 {
            expect(request(token, 1, word, 1), -2);
            expect(request(finish, 3, 0, 1), -2);
        }
        // Una espera por palabra. No repetir el envio al despertar.
        let ready = request(token, 25_000_000, 0, 0);
        if ready.0 == -2 && ready.1 == 0 { cancel(token, finish, proof) }
        if ready.0 != 0 || ready.1 != 1 { fail() }
        let reply = request(token, 2, 0, 1);
        if reply.0 != 0 || reply.1 != message(token ^ 6, generation) { fail() }
        proof = proof.rotate_left(7) ^ reply.1;
        if generation == 1 {
            // El primer buzon puede volver a usarse. Sus permisos no.
            expect(request(channel, 1, 0, 1), -2);
            expect(request(channel, 0, 0, 0), -2);
            expect(request(channel, 2, 0, 1), -2);
            expect(request(token + 512, 1, 0, 1), -2);
        }
        token += 256;
    }
    expect(request(token - 256, 0, 0, 0), -2);
    expect(request(token, 1, 0, 1), -2);
    expect(request(finish ^ 0x40000, 3, 0, 1), -2);
    if unsafe { marker.read_volatile() } != value { fail() }
    request(finish, 3, proof, 1);
    fail()
}

fn message(token: u64, generation: u32) -> u64 {
    match generation {
        1 => 0,
        2 => u64::MAX,
        _ => token ^ 0x5a5a,
    }
}

#[inline(always)]
fn cancel(token: u64, finish: u64, proof: u64) -> ! {
    expect(request(token, 0, 0, 0), -2);
    request(finish, 3, proof, 1);
    fail()
}

fn fail() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
