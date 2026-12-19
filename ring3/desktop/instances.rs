//! Prestamo sincrono. Solo el lector decide posicion, escala y foco.
//! Cada instancia tiene una pila privada y una superficie de 32x32 XRGB.
use super::{damage::Damage, Spaces, Reply, request, expect, note};

const TILE: usize = 0x404000;
const SIDE: i32 = 160;
const LEFT: i32 = 320;
const TOP: i32 = 184;

// La referencia solo vive mientras el lector posee la hoja R/NX.
pub fn surface(line: &mut [u32;800], y: i32) {
    if (y-TOP) as u32 >= SIDE as u32 { return; }
    let src = unsafe { &*(TILE as *const [u32;1024]) };
    let start = ((y-TOP)/5) as usize * 32;
    for (i,pixel) in line[320..480].iter_mut().enumerate() {
        if let Some(sample) = src.get(start+i/5) {
            *pixel = *sample & 0xffffff;
        }
    }
}

pub fn event(view: &mut Spaces, word: u64, rx: u64) -> Damage {
    let old = *view.seat();
    let page = view.page;
    let hit = word == 0x20100 && !view.left_held() && view.seat().panel==0;
    let changed = view.input(word);
    let mut damage = if page!=view.page {
        Damage::switch(old.y,view.seat().y,old.panel!=view.seat().panel)
    } else if !changed {
        Damage::NONE
    } else if word >> 16 == 3 {
        Damage::cursor(old.y,view.seat().y)
    } else {
        Damage::PANEL
    };
    if page==view.page && view.seat().panel!=0 { return damage; }
    let x = view.seat().x as i32 - LEFT;
    let y = view.seat().y as i32 - TOP;
    let index = view.page as usize;
    let Some(slot) = view.tokens.get_mut(index) else { return Damage::NONE };
    let mut cmd = 0;
    if page == view.page {
        match word {
            0x1013d..=0x1013f => {
                if *slot==0 && word==0x1013f { return Damage::NONE; }
                damage = Damage::APP;
                if *slot!=0 {
                    let stale = *slot as u64;
                    expect(request(stale,2,0,1),0);
                    *slot = 0;
                    expect(request(stale,1,0,1),-2);
                    expect(request(stale,2,0,1),-2);
                    note(6,stale);
                }
                if word==0x1013f { note(5,0); return damage; }
                let Reply(status,id) = request(rx+43+index as u64,1,0,1);
                if status!=0 { note(5,0); return damage; }
                // El mismo indice con otra generacion o bits altos debe fallar.
                expect(request(id | (1<<32),1,0,1),-2);
                expect(request(id,2,1,1),-2);
                expect(request(id,1,0,0),-2);
                expect(request(rx+43+index as u64,1,0,1),-2);
                if id>>16 > 1 {
                    expect(request(id-0x10000,1,0,1),-2);
                    expect(request(id-0x10000,2,0,1),-2);
                }
                *slot = id as u32;
                cmd = word-0x1013c;
            }
            _ if hit && (x as u32)<160 && (y as u32)<160 && *slot!=0 => {
                cmd = 0x10000 | ((y as u64/5)<<8) | (x as u64/5);
            }
            _ => return damage,
        }
    }
    if *slot!=0 {
        let Reply(status,rows) = request(*slot as u64,1,cmd,1);
        if status!=0 {
            *slot = 0;
            note(7,status as u64);
            if page==view.page { damage = Damage::APP; }
        } else if cmd>=0x10000 {
            damage = Damage::tile(rows);
        }
    }
    note(5,*slot as u64);
    damage
}

#[inline(never)]
#[unsafe(export_name="app_worker")]
pub extern "C" fn run(reply: u64, cmd: u64) -> ! {
    // Solo fixture QEMU: Barras, espacio 2, generacion 1, al recibir un clic.
    #[cfg(app_recovery_demo)]
    if reply == 0x10021 && cmd >= 0x10000 {
        loop { core::hint::spin_loop(); }
    }
    // El kernel sustituye pila, prestamo y FX antes de entrar.
    // Ningun puntero sobrevive a la respuesta.
    unsafe {
        let kind = 0x402000 as *mut u64;
        let buffer = &mut *(TILE as *mut [u32;1024]);
        let mut dirty = 0u32;
        if cmd==1 || cmd==2 {
            if kind.read_volatile()!=0 || buffer.iter().any(|v| *v!=0) {
                core::arch::asm!("ud2",options(noreturn))
            }
            kind.write_volatile(cmd);
            for (i,pixel) in buffer.iter_mut().enumerate() {
                let x = i%32;
                let y = i/32;
                *pixel = if cmd==1 {
                    if (x/4+y/4)%2==0 { 0x272b51 } else { 0x383963 }
                } else { bar(x,y,4+(x/4*7)%23) };
            }
            #[cfg(app_doom_preview)]
            if cmd==1 { doom_preview(buffer); }
        } else if cmd>=0x10000 {
            let col = (cmd as usize & 31)/4;
            let row = (cmd as usize>>8)&31;
            let grid = kind.read_volatile()==1;
            for (y,line) in buffer.chunks_exact_mut(32).enumerate() {
                if grid && y/4!=row/4 { continue; }
                for (x,pixel) in line.iter_mut().enumerate().skip(col*4).take(4) {
                    let value = if grid { *pixel ^ 0x57d6b4 } else { bar(x,y,32-row) };
                    if *pixel!=value {
                        *pixel = value;
                        dirty |= 1 << y;
                    }
                }
            }
        }
        let _ = request(reply,1,dirty as u64,1);
        core::arch::asm!("ud2",options(noreturn))
    }
}

// Solo la variante de QEMU. Los datos se generan fuera del repositorio.
#[cfg(app_doom_preview)]
fn doom_preview(buffer: &mut [u32;1024]) {
    let data: &[u8;352] = include_bytes!(env!("BMO_DOOM_PREVIEW"));
    for (i,pixel) in buffer.iter_mut().enumerate() {
        let x = (i%32)*3/4;
        let y = (i/32)*3/4;
        let sample = data.get(64+y*12+x/2).copied().unwrap_or(0) >> ((x%2)*4);
        let palette = (sample as usize & 15)*4;
        if let Some([blue,green,red,_]) = data.get(palette..palette+4) {
            *pixel = u32::from_le_bytes([*blue,*green,*red,0]);
        }
    }
}

fn bar(x: usize, y: usize, height: usize) -> u32 {
    if x%4==3 || y+height<32 { 0x1b1c3e }
    else if x/4%2==0 { 0x66f2cb } else { 0xbca4ff }
}
