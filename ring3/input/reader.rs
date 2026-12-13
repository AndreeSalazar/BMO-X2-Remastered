#![no_std]
mod call;
#[cfg(unified)]
mod services;
use call::*;

fn record(n: &mut u64, value: u64) {
    // Solo el consumidor escribe en este diario de 128 palabras.
    unsafe {
        core::ptr::write_volatile((0x402100 + (*n & 127) * 8) as *mut u64, value);
        *n = n.wrapping_add(1);
        core::ptr::write_volatile(0x402000 as *mut u64, *n);
    }
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start(#[cfg(unified)] reply: u64, #[cfg(unified)] message: u64) -> ! {
    #[cfg(unified)]
    if reply != 0 {
        services::worker(reply, message)
    }
    #[cfg(unified)]
    let mut manager = services::Manager::new();
    let mut handle = 0x10005;
    let mut count = 0;
    let mut cancelled = 0u64;
    let mut keys = [0u64; 4];
    let mut buttons = 0u8;
    // La pila de reemplazo contiene solo el handle renovado. El diario
    // local empieza con una orden de soltar toda la entrada anterior.
    if unsafe { core::ptr::read_volatile(0x402008 as *const u32) } == 0x20005 {
        expect(request(handle, 0, 0, 0), -2);
        handle = 0x20005;
        record(&mut count, 0x40000);
    }
    expect(request(0x10004, 1, 0, 1), -2);
    expect(request(0x10003, 0, 0, 0), -2);
    // Si se perdio el emisor antes del primer turno, el token ya caduco.
    match request(handle, 1, 0, 1) {
        Reply(-2 | -3, 0) => {}
        _ => unsafe { core::arch::asm!("ud2", options(noreturn)) },
    }
    // El control de plazo demora el primer consumo con registros testigo.
    if unsafe { core::ptr::read_volatile(0x402050 as *const u8) } == 2 {
        work(0xcafef00d, 115_000_000);
    }
    expect(request(0x10006, 2, 1, 1), -2);
    loop {
        let Reply(status, word) = request(handle, 1, 0, 0);
        match status {
            0 => {
                if word == u64::MAX {
                    work(0xcafef00d, 115_000_000);
                }
                // Una palabra con aspecto de token no concede autoridad.
                if word == 0x10003 || word == 0x20003 {
                    expect(request(word, 0, 0, 0), -2);
                    #[cfg(unified)]
                    manager.begin(handle);

                }
                #[cfg(unified)]
                let word = manager.event(handle, word);
                let index = (word & 255) as usize;
                match word >> 16 {
                    1 => {
                        let slot = &mut keys[index >> 6];
                        let bit = 1u64 << (index & 63);
                        if word & 256 != 0 {
                            *slot |= bit
                        } else {
                            *slot &= !bit
                        }
                    }
                    2 if index < 8 => {
                        let bit = 1u8 << index;
                        if word & 256 != 0 {
                            buttons |= bit
                        } else {
                            buttons &= !bit
                        }
                    }
                    _ => {}
                }
                record(&mut count, word);
                // Control de QEMU con tecla y boton pulsados. La nueva
                // pila no hereda el indicador salvo la sonda de repeticion.
                if word == 0x20100 {
                    let mode = unsafe { core::ptr::read_volatile(0x402058 as *const u8) };
                    if mode == 1 {
                        unsafe { core::arch::asm!("ud2", options(noreturn)) }
                    }
                    if mode == 2 {
                        loop { core::hint::spin_loop() }
                    }
                }
            }
            -6 if word == 0 => {
                cancelled += 1;
                // Testigo privado en la pila del lector, fuera del diario.
                unsafe { core::ptr::write_volatile(0x402010 as *mut u64, cancelled) };
            }
            -5 if word == 0 => {
                // Primer testigo de plazo. No comparte pagina con el emisor.
                unsafe { core::ptr::write_volatile(0x402018 as *mut u64, 1) };
            }
            -2 if word == 0 => {
                expect(request(handle, 0, 0, 0), -2);
                for index in 0..256 {
                    if keys[index >> 6] & (1u64 << (index & 63)) != 0 {
                        record(&mut count, 0x10000 | index as u64);
                    }
                }
                for index in 0..8 {
                    if buttons & (1u8 << index) != 0 {
                        record(&mut count, 0x20000 | index as u64);
                    }
                }
                if handle == 0x20005 {
                    // Cuota agotada. El diario ya refleja las liberaciones.
                    unsafe { core::arch::asm!("ud2", options(noreturn)) }
                }
                keys = [0; 4];
                buttons = 0;
                handle = 0x20005;
            }
            _ => unsafe { core::arch::asm!("ud2", options(noreturn)) },
        }
    }
}
