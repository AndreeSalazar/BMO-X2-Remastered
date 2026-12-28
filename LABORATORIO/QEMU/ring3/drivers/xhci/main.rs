#![no_std]
// Perfil fijo Q35. Solo el transporte y la espera requieren unsafe.
#[allow(unused_attributes, dead_code)]
#[path = "../usb-hid-boot/src/lib.rs"]
mod hid;
mod rings;
mod service;
use rings::*;

#[unsafe(naked)]
#[unsafe(link_section = ".wait")]
extern "C" fn park(_handle: u64) {
    core::arch::naked_asm!("xor eax, eax", "syscall", "ret");
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".usb_entry")]
pub extern "C" fn usb_entry() -> ! {
    log(0, 0x10);
    let result = service::run();
    write(OP, 0);
    log(
        0,
        match result {
            Ok(()) => 0x80,
            Err(code) => 0xe0000000 | code,
        },
    );
    // Cierre terminal del banco limitado o fallo sin recuperacion.
    unsafe {
        core::arch::asm!("mov rax, [0xffffffff80000000]", "ud2", options(noreturn));
    }
}
