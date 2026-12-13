#![no_std]
#[allow(dead_code)]
#[path = "../input/call.rs"]
mod call;
use call::{request, expect, Reply};

fn check(ok: bool) {
    if !ok {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
}
fn spawn(factory: u64) -> u64 {
    let Reply(status, token) = request(factory, 1, 0, 1);
    check(status == 0 && token != 0);
    token
}
fn send(endpoint: u64, data: u64) {
    expect(request(endpoint, 1, data, 1), 0);
}
fn stop(endpoint: u64) {
    expect(request(endpoint, 2, 0, 1), 0);
    expect(request(endpoint, 0, 0, 0), -2);
    expect(request(endpoint, 2, 0, 1), -2);
}
fn receive(endpoint: u64, data: u64) {
    let Reply(status, value) = request(endpoint, 0, 0, 0);
    check(status == 0 && value == data);
}
fn loan(address: usize, value: u64) {
    // Solo tras CREATE y antes de revocar. La direccion es fija por slot.
    unsafe {
        let ptr = address as *mut u64;
        check(ptr.read_volatile() == 0 && ptr.add(511).read_volatile() == 0);
        ptr.write_volatile(value);
        ptr.add(511).write_volatile(!value);
    }
}
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(factory: u64) -> ! {
    expect(request(0, 1, 0, 1), -2);
    expect(request(factory, 1, 0, 1 << 32), -1);
    expect(request(factory | (1 << 40), 1, 0, 1), -2);
    expect(request(factory, 1, 1, 1), -3);
    expect(request(factory, 0, 0, 0), -2);
    let a = spawn(factory);
    let b = spawn(factory);
    check(a == 0x10010 && b == 0x10011);
    loan(0x404000, 0x1357);
    loan(0x405000, 0x2468);
    expect(request(factory, 1, 0, 1), -4);
    expect(request(factory, 2, 0, 1), -4);
    expect(request(a, 0, 0, 0), -4);
    expect(request(a, 1, 0, 0), -3);
    expect(request(a, 2, 1, 1), -3);
    expect(request(a+16, 1, 0, 1), -2);
    for i in 0..512u64 {
        send(a, i);
        send(b, i + 512);
        expect(request(a, 1, !i, 1), -4);
        receive(b, (i+512) ^ 0x2468 ^ (i<<32));
        receive(a, i ^ 0x1357 ^ (i<<32));
    }
    // El otro proceso debe avanzar despues de cada retirada.
    let mut old = a;
    for cause in 0..5u64 {
        send(old, u64::MAX - cause);
        expect(request(old, 0, 0, 0), if cause == 4 { -5 } else { -6 });
        let next = spawn(factory);
        check(next == old+0x10000);
        expect(request(old, 1, 23, 1), -2);
        loan(0x404000, 17);
        send(next, 18);
        receive(next, 3);
        old = next;
        send(b, cause);
        receive(b, cause ^ 0x2468 ^ ((512+cause)<<32));
    }
    send(old, 65);
    stop(old);
    stop(b);
    // Reutilizacion repetida con el mismo cupo de marcos.
    for epoch in 7..=70u64 {
        let token = spawn(factory);
        check(token == (epoch<<16)+16);
        loan(0x404000, epoch);
        send(token, epoch);
        receive(token, 0);
        stop(token);
    }
    unsafe {
        core::ptr::write_volatile(0x402000 as *mut u64, 0x5842_0047);
    }
    let _ = request(factory, 2, 0, 1);
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}
