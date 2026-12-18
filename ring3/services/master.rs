#![no_std]
#[allow(dead_code)]
#[path = "../input/call.rs"]
mod call;
use call::{expect, request};

// Cada apertura intercambia los papeles sin mover procesos ni sus handles.
// El coordinador envia 63 bases y FIN. El trabajador responde LISTO y 63 sumas.
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(mut token: u64, finish: u64, launch: u64, cpu: u64) -> ! {
    let coordinator = match (launch, cpu) {
        (2, 2) | (3, 4) => true,
        (2, 4) | (3, 2) => false,
        _ => fail(),
    };
    let mut proof = (coordinator as u64) << 32;
    let mut first = launch << 16;
    let end = first + 63 * 256;
    if coordinator {
        let mut expected = 0;
        loop {
            let job = if first == end { u64::MAX } else { first };
            let Some(sum) = exchange(token, job) else { break };
            if sum != expected { fail() }
            proof += sum;
            if first == end { break }
            expected = first * 256 + 32640;
            first += 256;
            token += 256;
        }
    } else {
        let mut result = 0;
        while let Some(job) = exchange(token, result) {
            if first == end {
                if job != u64::MAX { fail() }
                break;
            }
            if job != first { fail() }
            result = 0;
            let mut value = job;
            first += 256;
            while value < first {
                result += value;
                value += 1;
            }
            proof += result;
            token += 256;
        }
    }
    request(finish, 3, proof, 1);
    fail()
}

#[inline(always)]
fn exchange(token: u64, word: u64) -> Option<u64> {
    let sent = request(token, 1, word, 1);
    if sent.0 == -2 && sent.1 == 0 { return None }
    expect(sent, 0);
    let ready = request(token, 25_000_000, 0, 0);
    if ready.0 == -2 && ready.1 == 0 { return None }
    if ready.0 != 0 || ready.1 != 1 { fail() }
    let reply = request(token, 2, 0, 1);
    if reply.0 != 0 { fail() }
    Some(reply.1)
}

#[inline(always)]
fn fail() -> ! {
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
