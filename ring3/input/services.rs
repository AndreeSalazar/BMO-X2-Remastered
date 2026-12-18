// El lector guarda handles, nunca direcciones de marcos fisicos.
// Una instancia por clase de entrada. La prestacion es sincrona.
use super::call::{expect, request, Reply};

fn check(ok: bool) {
    if !ok {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
}

fn open(rx: u64, slot: usize) -> u64 {
    let factory = rx + 3 + slot as u64;
    let Reply(code, handle) = request(factory, 1, 0, 1);
    check(code == 0 && handle & 65535 == 16 + slot as u64);
    expect(request(factory, 1, 0, 1), -2);
    expect(request(handle | (1 << 48), 1, 0, 1), -2);
    // Inicio y fin del prestamo, sin solape con la pila o el diario.
    let loan = (0x404000 + slot * 4096) as *mut u64;
    unsafe {
        check(loan.read_volatile() == 0 && loan.add(511).read_volatile() == 0);
        loan.write_volatile(handle);
        loan.add(511).write_volatile(!handle);
    }
    handle
}

#[cfg(workspaces)]
#[path = "../desktop/navigation.rs"]
mod navigation;

pub struct Manager {
    #[cfg(workspaces)]
    nav: navigation::Navigation,
    handles: [u64; 2],
    count: [u64; 2],
}

impl Manager {
    pub const fn new() -> Self {
        Self {
            handles: [0; 2], count: [0; 2],
            #[cfg(workspaces)]
            nav: navigation::Navigation::new(),
        }
    }

    pub fn begin(&mut self, rx: u64) {
        #[cfg(workspaces)]
        self.nav.disconnect();
        for i in 0..2 {
            let old = self.handles[i];
            expect(request(old, 1, 0, 1), -2);
            let first = open(rx, i);
            expect(request(first, 2, 0, 1), 0);
            expect(request(first, 2, 0, 1), -2);
            let live = open(rx, i);
            check(live == first + 65536 && live != old);
            expect(request(first, 1, 0, 1), -2);
            self.handles[i] = live;
            self.count[i] = 0;
            self.record(i);
        }
    }

    fn record(&self, i: usize) {
        // Testigo privado para QMP. El kernel nunca consulta estos campos.
        unsafe {
            let log = 0x402080 as *mut u64;
            log.add(i).write_volatile(self.handles[i]);
            log.add(2+i).write_volatile(self.count[i]);
        }
    }

    pub fn event(&mut self, rx: u64, word: u64) -> u64 {
        // Los dos testigos USB comparten los bits altos con las clases HID.
        if word == 0x10003 || word == 0x20003 {
            return word;
        }
        let i = match word >> 16 {
            1 => 0,
            2 | 3 => 1,
            _ => return word,
        };
        if word == 0x10104 && self.count[0] == 0 {
            // Controles del banco. La pila de entrega normal viene a cero.
            let mode = unsafe { (0x402060 as *const u8).read_volatile() };
            if mode != 0 {
                let old = self.handles[0];
                expect(request(old, 1, u64::MAX - mode as u64, 1), if mode == 5 { -5 } else { -6 });
                expect(request(old, 1, 0, 1), -2);
                self.handles[0] = open(rx, 0);
                check(self.handles[0] == old + 65536);
                unsafe { (0x4020a0 as *mut u64).write_volatile(mode as u64) };
            }
        }
        let Reply(code, value) = request(self.handles[i], 1, word, 1);
        self.count[i] += 1;
        check(code == 0 && value >> 32 == self.count[i] && value as u32 as u64 == word);
        self.record(i);
        #[cfg(workspaces)]
        {
            self.nav.event(value as u32 as u64);
            // Pila privada del lector. Entre el estado del gestor y el diario.
            unsafe { (0x4020a8 as *mut u64).write_volatile(self.nav.snapshot()) };
        }
        value as u32 as u64
    }
}

// Entrada nueva por peticion. La secuencia persiste en la pila privada de
// la instancia. El gestor conserva FX y su marco hasta recibir la respuesta.
pub fn worker(reply: u64, word: u64) -> ! {
    let loan = 0x404000 as *const u64;
    let count = 0x402000 as *mut u64;
    unsafe {
        let channel = loan.read_volatile();
        check(channel + 16 == reply && loan.add(511).read_volatile() == !channel);
        let seq = count.read_volatile() + 1;
        count.write_volatile(seq);
        match u64::MAX - word {
            1 => core::arch::asm!("mov qword ptr [0x404000], 0", options(nostack)),
            2 => core::arch::asm!("mov rax, [0x405000]", out("rax") _, options(nostack)),
            3 => core::arch::asm!("mov rax, [0x406000]", out("rax") _, options(nostack)),
            4 => core::arch::asm!("ud2", options(noreturn)),
            5 => loop { core::hint::spin_loop() },
            6 => { let _ = request(reply ^ 1, 1, word, 1); }
            7 => { let _ = request(0x10003, 1, word, 1); }
            _ => {
                let class = word >> 16;
                check(if reply & 1 == 0 { class == 1 } else { class == 2 || class == 3 });
                let _ = request(reply, 1, (seq << 32) | word, 1);
            }
        }
        core::arch::asm!("ud2", options(noreturn))
    }
}
