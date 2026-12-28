use super::{
    hid::{InputEvent, InputState},
    park,
    rings::*,
};

fn emit(event: InputEvent) {
    let value = match event {
        InputEvent::Key { usage, down } => 0x10000 | (down as u32) << 8 | usage as u32,
        InputEvent::Button { index, down } => 0x20000 | (down as u32) << 8 | index as u32,
        InputEvent::Motion { dx, dy } => 0x30000 | ((dy as u8 as u32) << 8) | dx as u8 as u32,
    };
    let count = read(0x402024);
    log(0x100 + 4 * (count & 63), value);
    log(36, count.wrapping_add(1));
}

impl Controller {
    pub(super) fn release(&mut self, dev: u32) {
        if dev == 0 {
            self.input.disconnect_keyboard(emit);
        } else {
            self.input.disconnect_mouse(emit);
        }
    }

    pub(super) fn report(&mut self, dev: u32, packet: [u8; 8]) -> Result<(), u32> {
        let value = if dev == 0 {
            self.input.keyboard(&packet, emit).map_err(|_| 0x71u32)?;
            (packet[2] == 4) as u32
        } else {
            self.input.mouse(&packet[..4], emit).map_err(|_| 0x72u32)?;
            packet[0] as u32 | ((packet[1] as u32) << 8) | ((packet[2] as u32) << 16)
        };
        if self.step < 4 {
            log(16 + self.step * 4, value);
        }
        self.step = self.step.wrapping_add(1);
        Ok(())
    }

    fn reconcile(&mut self, dev: u32, persistent: bool) -> Result<(), u32> {
        let sc = port(dev);
        let state = read(sc);
        let mask = 1 << dev;
        let present = state & 1 != 0;
        let changed = state & (1 << 17) != 0;
        if changed || (!present && self.online & mask != 0) {
            write(sc, 0xfe0200);
            self.rejected &= !mask;
            if self.online & mask != 0 {
                self.release(dev);
                self.detach(dev)?;
            }
        }
        if present && (self.online | self.rejected) & mask == 0 {
            if let Err(code) = self.attach(dev) {
                if !persistent || code != 0x38 {
                    return Err(code);
                }
                self.detach(dev)?;
                self.rejected |= mask;
                log(44, read(0x40202c).wrapping_add(1));
                return Ok(());
            }
            self.online |= mask;
            self.submit(dev);
            let offset = 56 + dev * 4;
            log(offset, read(0x402000 + offset).wrapping_add(1));
        }
        Ok(())
    }

    fn serve(&mut self, persistent: bool) -> Result<(), u32> {
        let mut rounds = 0;
        loop {
            self.changed = false;
            // Reconocer antes de vaciar la cola. Un nuevo evento mantiene
            // INTx activo hasta la siguiente vuelta, incluso antes de WAIT.
            write(OP + 4, 8);
            write(RT, 3);
            for dev in 0..2 {
                self.reconcile(dev, persistent)?;
            }
            for _ in 0..32 {
                if !self.pending() {
                    break;
                }
                self.consume(0, 0, 0)?;
            }
            if self.changed || self.pending() {
                rounds += 1;
                if rounds > 8 {
                    return Err(0x3a);
                }
                continue;
            }
            rounds = 0;
            if !persistent && self.step == 4 {
                return Ok(());
            }
            log(40, self.online);
            log(0, if persistent { 0x90 } else { 0x40 + self.step });
            write(OP, 5);
            park(0x10003);
        }
    }
}

pub fn run() -> Result<(), u32> {
    if read(BAR) != 0x01000040
        || read(BAR + 0x10) & 4 != 0
        || read(BAR + 0x14) != 0x2000
        || read(BAR + 0x18) != 0x1000
    {
        return Err(1);
    }
    let mode = read(0x402020);
    let persistent = mode >= 2;
    for attempt in 0..3 {
        write(OP, 0);
        wait(OP + 4, 1, 1)?;
        write(OP, 2);
        wait(OP, 2, 0)?;
        wait(OP + 4, 0x800, 0)?;
        let mut bus = Controller::start(
            InputState::default(),
            mode == 1 || (mode == 3 && attempt == 0),
        )?;
        match bus.serve(persistent) {
            Ok(()) => {
                write(OP, 0);
                return wait(OP + 4, 1, 1);
            }
            Err(code) if !persistent || attempt == 2 => return Err(code),
            Err(code) => {
                bus.release(0);
                bus.release(1);
                log(48, attempt + 1);
                log(52, code);
            }
        }
    }
    Err(0x39)
}
