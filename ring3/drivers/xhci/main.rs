#![no_std]
// Q35, QEMU xHCI, dos dispositivos high speed en puertos raiz 5 y 6.
// Perfil sin asignador. El unico buffer DMA es la pagina IOVA 0x1000.
#[allow(unused_attributes, dead_code)]
#[path = "../usb-hid-boot/src/lib.rs"]
mod hid;
mod rings;
use rings::*;

fn service() -> Result<(), u32> {
    if read(BAR) != 0x01000040
        || read(BAR + 0x10) & 4 != 0
        || read(BAR + 0x14) != 0x2000
        || read(BAR + 0x18) != 0x1000
    {
        return Err(1);
    }
    write(OP, 0);
    wait(OP + 4, 1, 1)?;
    write(OP, 2);
    wait(OP, 2, 0)?;
    wait(OP + 4, 0x800, 0)?;
    log(0, 0x11);
    let mut bus = Controller::start()?;
    for device in 0..2 {
        log(0, 0x20 + device);
        bus.attach(device)?;
    }
    for step in 0..4 {
        let packet = bus.receive(step)?;
        let value = if step < 2 {
            let k = hid::KeyboardReport::decode(&packet).map_err(|_| 0x71u32)?;
            k.key_down(4) as u32
        } else {
            let m = hid::MouseReport::decode(&packet[..4]).map_err(|_| 0x72u32)?;
            m.buttons as u32 | ((m.dx as u8 as u32) << 8) | ((m.dy as u8 as u32) << 16)
        };
        log(16 + step * 4, value);
    }
    write(OP, 0);
    wait(OP + 4, 1, 1)
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".usb_entry")]
pub extern "C" fn usb_entry() -> ! {
    log(0, 0x10);
    let result = service();
    write(OP, 0);
    log(
        0,
        match result {
            Ok(()) => 0x80,
            Err(code) => 0xe0000000 | code,
        },
    );
    // Fin de la sonda en el manejador de fallo de usuario.
    unsafe {
        core::arch::asm!("mov rax, [0xffffffff80000000]", "ud2", options(noreturn));
    }
}
