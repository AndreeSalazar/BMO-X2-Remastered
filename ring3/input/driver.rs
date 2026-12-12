#![no_std]
mod call;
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

fn send(word: u64) {
    let tx = token() | 4;
    expect(request(tx, 1, word, 1), 0);
    // La primera palabra debe sobrevivir al intento de sobreescritura.
    expect(request(tx, 1, !word, 1), -4);
    expect(request(tx, 0, 0, 0), -4);
    expect(request(tx, 1, 0, 0), 0);
    expect(request(tx, 0, 0, 0), 0);
}

#[unsafe(naked)]
#[unsafe(link_section = ".exit")]
extern "C" fn exit() -> ! {
    core::arch::naked_asm!("ud2")
}

fn retire() -> ! {
    write(OP, 0);
    if wait(OP + 4, 1, 1).is_err() {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
    exit()
}

// El diario local del servicio se drena antes de ceder a IRQ10.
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
    expect(request(token() | 3, 0, 0, 0), 0);
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    let base = token();
    let tx = base | 4;
    expect(request(0, 1, 1, 1), -2);
    expect(request(base | 5, 1, 7, 1), -2);
    expect(request(tx, 1, 1, 2), -1);
    expect(request(tx, 2, 1, 1), -3);
    if base == 0x20000 {
        expect(request(0x10003, 0, 0, 0), -2);
        expect(request(0x10004, 1, 9, 1), -2);
    }
    send(0);
    send(u64::MAX);
    send(base | 3);
    if let Err(code) = service::run() {
        log(0, 0xe0000000 | code);
    }
    retire()
}
