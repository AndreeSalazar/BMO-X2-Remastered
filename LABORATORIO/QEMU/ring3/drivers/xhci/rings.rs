// Contextos de 32 bytes. La pagina contiene DCBAA, ERST, anillos y buffers.
// Los indices y longitudes se eligen en el driver, nunca desde un TRB recibido.
use core::sync::atomic::{Ordering, fence};
pub const BAR: u32 = 0x406000;
pub const OP: u32 = BAR + 0x40;
const DB: u32 = BAR + 0x2000;
pub(super) const RT: u32 = BAR + 0x1020;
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
    publish(at, p, high, len, flags | 1)
}
fn publish(at: u32, p: u32, high: u32, len: u32, flags: u32) {
    put(at, p);
    put(at + 4, high);
    put(at + 8, len);
    fence(Ordering::Release);
    put(at + 12, flags);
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

pub fn port(dev: u32) -> u32 {
    OP + 0x440 + 16 * dev
}

pub struct Controller {
    event: u32,
    command: u32,
    slots: [u32; 2],
    turn: [u32; 2],
    pub input: super::hid::InputState,
    pub changed: bool,
    pub online: u32,
    pub rejected: u32,
    pub step: u32,
}
impl Controller {
    pub fn start(input: super::hid::InputState, fault: bool) -> Result<Self, u32> {
        // Solo tras HCRST y CNR=0. Olvidar ciclos de una sesion anterior.
        for i in 0..1024 {
            put(4 * i, 0)
        }
        put(0x40, IO + 0x100);
        put(0x48, 32);
        pair(OP + 0x30, IO);
        let base = if fault { 0x2000 } else { IO };
        pair(OP + 0x18, base + 0x81);
        write(OP + 0x38, 2);
        write(RT + 8, 1);
        pair(RT + 0x18, IO + 0x100);
        pair(RT + 0x10, IO + 0x40);
        write(OP, 1);
        wait(OP + 4, 1, 0)?;
        Ok(Self {
            event: 0,
            command: 0,
            slots: [0; 2],
            turn: [0; 2],
            input,
            changed: false,
            online: 0,
            rejected: 0,
            step: 0,
        })
    }
    fn offset(&self) -> u32 {
        0x100 + (self.event & 31) * 16
    }
    pub fn pending(&self) -> bool {
        read(DMA + self.offset() + 12) & 1 == 1 ^ (self.event >> 5)
    }
    // Una orden o transferencia por anillo. El enlace invierte el ciclo.
    fn queue(pos: u32, p: u32, len: u32, flags: u32, phase: u32, slot: u32, ep: u32) {
        let cycle = (phase >> 1) ^ 1;
        if phase & 1 != 0 {
            publish(pos + 32, IO + pos, 0, 0, (6 << 10) | 2 | cycle);
        }
        publish(pos + (phase & 1) * 16, p, 0, len, flags | cycle);
        fence(Ordering::SeqCst);
        write(DB + 4 * slot, ep);
    }
    pub fn submit(&mut self, dev: u32) {
        if dev > 1 {
            return;
        }
        let n = dev as usize;
        let pos = 0x800 + dev * 0x100;
        let buf = 0xa00 + dev * 32 + (self.turn[n] & 1) * 16;
        Self::queue(
            pos,
            IO + buf,
            8 - 4 * dev,
            (1 << 10) | 32 | 4,
            self.turn[n],
            self.slots[n],
            3,
        );
    }
    pub fn consume(&mut self, kind: u32, ptr: u32, slot: u32) -> Result<bool, u32> {
        let at = DMA + self.offset();
        fence(Ordering::Acquire);
        let flags = read(at + 12);
        let status = read(at + 8);
        let addr = read(at);
        let high = read(at + 4);
        self.event = (self.event + 1) & 63;
        pair(RT + 0x18, IO + self.offset() + 8);
        let ty = (flags >> 10) & 63;
        if ty == 34 {
            self.changed = true;
            return Ok(false);
        }
        let id = flags >> 24;
        let ep = (flags >> 16) & 31;
        if ty == 32 && ep == 3 {
            let dev = (id != self.slots[0]) as u32;
            let n = dev as usize;
            if id == 0
                || id != self.slots[n]
                || high != 0
                || addr != IO + 0x800 + dev * 0x100 + (self.turn[n] & 1) * 16
            {
                return Err(0x36);
            }
            if self.online & (1 << dev) == 0 || read(port(dev)) & 0x20001 != 1 {
                return Ok(false);
            }
            if status != 0x1000000 {
                return Err(0x37);
            }
            let buf = DMA + 0xa00 + dev * 32 + (self.turn[n] & 1) * 16;
            let mut packet = [0u8; 8];
            for (i, b) in packet.iter_mut().enumerate() {
                *b = unsafe { core::ptr::read_volatile((buf + i as u32) as *const u8) };
            }
            self.report(dev, packet)?;
            self.turn[n] = (self.turn[n] + 1) & 3;
            self.submit(dev);
            return Ok(false);
        }
        if kind == 0
            || ty != kind
            || id != slot
            || high != 0
            || addr != IO + ptr
            || status >> 24 != 1
            || (ty == 32 && (ep != 1 || status & 0xffffff != 0))
        {
            return Err(0x32);
        }
        Ok(true)
    }
    fn completion(&mut self, kind: u32, ptr: u32, slot: u32) -> Result<(), u32> {
        for _ in 0..2_000_000 {
            if self.pending() && self.consume(kind, ptr, slot)? {
                return Ok(());
            }
            core::hint::spin_loop();
        }
        Err(0x31)
    }
    fn issue(&mut self, kind: u32, slot: u32) -> Result<(), u32> {
        let p = if kind == 9 || kind == 10 {
            0
        } else {
            IO + INPUT
        };
        let id = if kind == 9 { 0 } else { slot };
        Self::queue(0x80, p, 0, (kind << 10) | (id << 24), self.command, 0, 0);
        let pos = 0x80 + (self.command & 1) * 16;
        self.command = (self.command + 1) & 3;
        self.completion(33, pos, slot)
    }
    pub fn detach(&mut self, dev: u32) -> Result<(), u32> {
        if dev > 1 {
            return Err(0x35);
        }
        self.online &= !(1 << dev);
        let slot = self.slots[dev as usize];
        self.issue(10, slot)?;
        self.slots[dev as usize] = 0;
        put(8 * slot, 0);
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
        let slot = if self.slots[(1 - dev) as usize] == 1 {
            2
        } else {
            1
        };
        self.slots[dev as usize] = slot;
        self.turn[dev as usize] = 0;
        for i in 0..64 {
            put(0x300 + dev * 0x100 + i * 4, 0);
            put(0x600 + dev * 0x100 + i * 4, 0);
            put(0x800 + dev * 0x100 + i * 4, 0);
        }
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
        // SET_CONFIGURATION(1), SET_IDLE(0). Activar HID antes de
        // publicar el puerto y pedir informes solo al cambiar el estado.
        for (offset, setup) in [(48, 0x10900), (80, 0x0a21)] {
            let pos = ctrl + offset;
            trb(pos, setup, 0, 8, (2 << 10) | 64);
            trb(pos + 16, 0, 0, 0, (4 << 10) | (1 << 16) | 32);
            fence(Ordering::SeqCst);
            write(DB + 4 * slot, 1);
            self.completion(32, pos + 16, slot)?;
        }
        put(INPUT + 4, 9);
        put(INPUT + 32, (3 << 27) | (3 << 20));
        put(INPUT + 128, 6 << 16);
        put(INPUT + 132, (size << 16) | (7 << 3) | 6);
        put(INPUT + 136, IO + ep + 1);
        put(INPUT + 144, size | (size << 16));
        self.issue(12, slot)
    }
}
