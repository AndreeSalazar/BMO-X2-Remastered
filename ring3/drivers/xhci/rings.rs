// Contextos de 32 bytes. La pagina contiene DCBAA, ERST, anillos y buffers.
// Los indices y longitudes se eligen en el driver, nunca desde un TRB recibido.
use core::sync::atomic::{Ordering, fence};
pub const BAR: u32 = 0x406000;
pub const OP: u32 = BAR + 0x40;
const DB: u32 = BAR + 0x2000;
const RT: u32 = BAR + 0x1020;
const DMA: u32 = 0x405000;
const IO: u32 = 0x1000;
const INPUT: u32 = 0x500;

// Ventanas fijas concedidas al entrar. Direcciones de 32 bits alineadas
// y derivadas de constantes locales. El dispositivo no entrega punteros CPU.
pub(super) fn read(address: u32) -> u32 {
    unsafe { core::ptr::read_volatile(address as *const u32) }
}
pub(super) fn write(address: u32, value: u32) {
    unsafe {
        core::ptr::write_volatile(address as *mut u32, value);
    }
}
pub fn log(offset: u32, value: u32) {
    write(0x402000 + offset, value)
}
fn put(offset: u32, value: u32) {
    write(DMA + offset, value)
}
fn pair(address: u32, value: u32) {
    write(address, value);
    write(address + 4, 0)
}
fn trb(at: u32, p: u32, high: u32, len: u32, flags: u32) {
    put(at, p);
    put(at + 4, high);
    put(at + 8, len);
    fence(Ordering::Release);
    put(at + 12, flags | 1);
}
pub fn wait(at: u32, mask: u32, value: u32) -> Result<(), u32> {
    for _ in 0..2_000_000 {
        if read(at) & mask == value {
            return Ok(());
        }
        core::hint::spin_loop();
    }
    Err(0x10000 | (at - BAR))
}

pub struct Controller {
    event: u32,
    command: u32,
}
impl Controller {
    pub fn start() -> Result<Self, u32> {
        put(0x40, IO + 0x100);
        put(0x48, 32);
        pair(OP + 0x30, IO);
        // Variante negativa del banco. El comando queda fuera del dominio.
        let base = if read(0x402020) == 1 { 0x2000 } else { IO };
        pair(OP + 0x18, base + 0x81);
        write(OP + 0x38, 2);
        write(RT + 8, 1);
        pair(RT + 0x18, IO + 0x100);
        pair(RT + 0x10, IO + 0x40);
        write(OP, 1);
        wait(OP + 4, 1, 0)?;
        Ok(Self {
            event: 0x100,
            command: 0x80,
        })
    }
    fn completion(&mut self, kind: u32, ptr: u32, slot: u32) -> Result<u32, u32> {
        for _ in 0..32 {
            if self.event >= 0x300 {
                return Err(0x30);
            }
            let at = DMA + self.event;
            for _ in 0..10_000_000 {
                if read(at + 12) & 1 != 0 {
                    break;
                }
                core::hint::spin_loop();
            }
            let flags = read(at + 12);
            if flags & 1 == 0 {
                return Err(0x31);
            }
            fence(Ordering::Acquire);
            let status = read(at + 8);
            let addr = read(at);
            let high = read(at + 4);
            self.event += 16;
            pair(RT + 0x18, IO + self.event + 8);
            let ty = (flags >> 10) & 63;
            if ty == 34 {
                continue;
            }
            log(4, flags);
            log(8, status);
            log(12, addr);
            if (kind == 32 && ((flags >> 16) & 31) != (if ptr < 0x800 { 1 } else { 3 }))
                || ty != kind
                || addr != IO + ptr
                || high != 0
                || flags >> 24 != slot
                || status >> 24 != 1
            {
                return Err(0x32);
            }
            return Ok(status & 0xffffff);
        }
        Err(0x33)
    }
    fn issue(&mut self, kind: u32, slot: u32) -> Result<(), u32> {
        let pos = self.command;
        if pos >= 0xf0 {
            return Err(0x34);
        }
        self.command += 16;
        let (p, id) = if kind == 9 {
            (0, 0)
        } else {
            (IO + INPUT, slot)
        };
        trb(pos, p, 0, 0, (kind << 10) | (id << 24));
        fence(Ordering::SeqCst);
        write(DB, 0);
        self.completion(33, pos, slot)?;
        Ok(())
    }
    pub fn attach(&mut self, dev: u32) -> Result<(), u32> {
        let port = 5 + dev;
        let sc = OP + 0x400 + 16 * (port - 1);
        if read(sc) & 1 == 0 {
            return Err(0x35);
        }
        write(sc, 0x210);
        wait(sc, 0x13, 3)?;
        if (read(sc) >> 10) & 15 != 3 {
            return Err(0x36);
        }
        write(sc, 0xfe0200);
        let slot = dev + 1;
        let ctrl = 0x600 + dev * 0x100;
        let ep = 0x800 + dev * 0x100;
        put(8 * slot, IO + 0x300 + dev * 0x100);
        self.issue(9, slot)?;
        for i in 0..48 {
            put(INPUT + 4 * i, 0)
        }
        put(INPUT + 4, 3);
        put(INPUT + 32, (1 << 27) | (3 << 20));
        put(INPUT + 36, port << 16);
        put(INPUT + 68, (64 << 16) | (4 << 3) | 6);
        put(INPUT + 72, IO + ctrl + 1);
        put(INPUT + 80, 8);
        self.issue(11, slot)?;
        // GET_DESCRIPTOR(Configuration) del perfil HID de una interfaz.
        let descriptor = 0xb00 + dev * 64;
        trb(ctrl, 0x02000680, 34 << 16, 8, (2 << 10) | 64 | (3 << 16));
        trb(ctrl + 16, IO + descriptor, 0, 34, (3 << 10) | (1 << 16));
        trb(ctrl + 32, 0, 0, 0, (4 << 10) | 32);
        fence(Ordering::SeqCst);
        write(DB + 4 * slot, 1);
        self.completion(32, ctrl + 32, slot)?;
        let size = if dev == 0 { 8 } else { 4 };
        let endpoint = DMA + descriptor;
        // Solo configuracion 1, HID boot, EP1 IN interrupt, intervalo HS 7.
        // No se usa ninguna longitud de dispositivo para indexar memoria.
        if read(endpoint) != 0x00220209
            || read(endpoint + 4) & 0xffff != 0x0101
            || read(endpoint + 8) >> 8 != 0x000409
            || read(endpoint + 12) != 0x01030100
            || read(endpoint + 16) != 0x21090001 + dev
            || read(endpoint + 24) >> 24 != 7
            || read(endpoint + 28) != (size << 24) | 0x038105
            || read(endpoint + 32) & 0xffff != 0x0700
        {
            return Err(0x38);
        }
        let ctrl = ctrl + 48;
        // SET_CONFIGURATION(1), control sin datos.
        trb(ctrl, 0x10900, 0, 8, (2 << 10) | 64);
        trb(ctrl + 16, 0, 0, 0, (4 << 10) | (1 << 16) | 32);
        fence(Ordering::SeqCst);
        write(DB + 4 * slot, 1);
        self.completion(32, ctrl + 16, slot)?;
        put(INPUT + 4, 9);
        put(INPUT + 32, (3 << 27) | (3 << 20));
        put(INPUT + 128, 6 << 16);
        put(INPUT + 132, (size << 16) | (7 << 3) | 6);
        put(INPUT + 136, IO + ep + 1);
        put(INPUT + 144, size | (size << 16));
        self.issue(12, slot)
    }
    pub fn receive(&mut self, step: u32) -> Result<[u8; 8], u32> {
        let dev = step / 2;
        let pos = 0x800 + dev * 0x100 + (step % 2) * 16;
        let buf = 0xa00 + step * 16;
        let len = if dev == 0 { 8 } else { 4 };
        trb(pos, IO + buf, 0, len, (1 << 10) | 32 | 4);
        fence(Ordering::SeqCst);
        write(DB + 4 * (dev + 1), 3);
        log(0, 0x40 + step);
        let residual = self.completion(32, pos, dev + 1)?;
        if residual != 0 {
            return Err(0x37);
        }
        let mut packet = [0u8; 8];
        for (n, b) in packet[..len as usize].iter_mut().enumerate() {
            *b = unsafe { core::ptr::read_volatile((DMA + buf + n as u32) as *const u8) };
        }
        Ok(packet)
    }
}
