#![no_std]
mod call;
#[path = "../drivers/contract.rs"]
mod contract;
use contract::{Cancellation, Interrupt, Publisher, Reset};
#[allow(unused_attributes, dead_code)]
#[path = "../drivers/usb-hid-boot/src/lib.rs"]
mod hid;
#[path = "../drivers/xhci/rings.rs"]
mod rings;
#[path = "../drivers/xhci/service.rs"]
mod service;
use call::*;
use rings::*;

fn token() -> u64 {
    (read(0x402008) as u64) << 16
}

// Vencer WAIT_SPACE no revierte el envio. Reintentar solo la espera.
fn space(tx: u64) {
    for _ in 0..8 {
        match Publisher(tx).space(true) {
            Reply(0, 0) => return,
            Reply(-5, 0) => log(92, read(0x40205c).wrapping_add(1)),
            _ => break,
        }
    }
    retire()
}

fn send(word: u64) {
    let tx = token() | 4;
    match Publisher(tx).send(word) {
        Reply(-7, 0) => {
            expect(Interrupt(token() | 3).wait(), 0);
            expect(Publisher(tx).send(word), 0);
        }
        result => expect(result, 0),
    }
    space(tx);
    expect(Publisher(tx).space(false), 0);
}

#[unsafe(naked)]
#[unsafe(link_section = ".exit")]
extern "C" fn exit() -> ! {
    core::arch::naked_asm!("ud2")
}

#[inline(never)]
fn retire() -> ! {
    write(OP, 0);
    if wait(OP + 4, 1, 1).is_err() {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
    exit()
}

// El diario local del servicio se drena antes de ceder a INTx.
fn park(_: u64) {
    let end = read(0x402024);
    let start = read(0x402040);
    if end.wrapping_sub(start) > 64 {
        retire()
    }
    for n in 0..end.wrapping_sub(start) {
        let index = start.wrapping_add(n) & 63;
        send(read(0x402100 + 4 * index) as u64);
    }
    log(64, end);
    if read(0x402044) != 0 && end >= 3 {
        retire()
    }
    expect(Interrupt(token() | 3).wait(), 0);
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    // La puerta de recuperacion solo entrega la primera pagina del BAR.
    let reset = read(0x40200c) as u64;
    if reset != 0 {
        expect(request(0x10003, 3, 0, 1), -2);
        expect(request(0x20003, 3, 0, 1), -2);
        expect(request(reset, 3, 0, 0), -3);
        expect(request(reset, 2, 0, 1), -3);
        expect(request(reset, 3, 1, 1), -3);
        write(OP, 0);
        if wait(OP + 4, 1, 1).is_ok() {
            write(OP, 2);
            if wait(OP, 2, 0).is_ok() && wait(OP + 4, 0x801, 1).is_ok() {
                // En exito se consume el permiso y se entra con pila limpia.
                Reset(reset).finish();
            }
        }
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
    expect(request(0x20007, 3, 0, 1), -2);
    let base = token();
    let grant = base | 6;
    let tx = base | 4;
    expect(request(0, 1, 1, 1), -2);
    expect(request(base | 5, 1, 7, 1), -2);
    expect(request(tx, 1, 1, 2), -1);
    expect(request(grant, 2, 0, 1), -3);
    expect(request(tx, 2, 1, 1), -3);
    expect(request(grant, 1, 1, 1), -3);
    expect(request(base | 5, 2, 1, 1), -2);
    if base == 0x20000 {
        expect(request(0x10003, 0, 0, 0), -2);
        expect(request(0x10004, 1, 9, 1), -2);
    }
    if base == 0x10000 {
        // Antes del primer WAIT no existe una espera que cancelar.
        expect(request(grant, 2, 1, 1), -2);
        expect(request(tx, 1, 0, 1), 0);
        expect(request(tx, 1, u64::MAX, 1), -4);
        expect(request(tx, 0, 0, 0), -4);
        space(tx);
    } else {
        expect(request(0x10006, 2, 1, 1), -2);
        send(0);
    }
    let Reply(status, ticket) = Cancellation(grant).pending();
    // Ambos valores ya son locales. Compararlos juntos conserva el ELF medido.
    if !((status == 0) & (ticket != 0)) {
        retire()
    }
    expect(request(grant, 2, ticket + 1, 1), -2);
    let Reply(status, result) = Cancellation(grant).cancel(ticket);
    // El control de frontera inyecta una lectura igual o posterior al plazo.
    if result != 0 || !matches!(status, 0 | -5) {
        retire()
    }
    log(88, status as u32);
    // El lector volvio a armar la espera en el mismo canal.
    expect(request(grant, 2, ticket, 1), -2);
    expect(request(tx, 1, u64::MAX, 1), 0);
    work(0x12345678, 450_000_000);
    space(tx);
    send(base | 3);
    if read(0x402054) != 0 {
        // Sonda de cuota. Tres envios iniciales y 61 palabras opacas.
        for n in 0..61 {
            send(0x80000000 + n);
        }
        expect(request(tx, 1, 42, 1), -7);
        expect(request(tx, 1, 43, 1), -7);
    }
    if let Err(code) = service::run() {
        log(0, 0xe0000000 | code);
    }
    retire()
}
