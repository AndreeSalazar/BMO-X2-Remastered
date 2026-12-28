//! Primera lectura de un IWAD real en el invitado. No enlaza el motor.
#![no_std]
use core::arch::{asm,naked_asm};

const ASSET: *const u8 = 0x800000 as *const u8;
const SCREEN: *mut u32 = 0x420000 as *mut u32;
const LIMIT: usize = 32*1024*1024;
const fn asset_len() -> usize {
    let bytes = env!("BMO_ASSET_BYTES").as_bytes();
    let mut len = 0usize;
    let mut i = 0;
    while i < bytes.len() {
        let b = bytes[i];
        assert!(b >= b'0' && b <= b'9' && len <= LIMIT);
        len = len*10 + (b-b'0') as usize;
        i += 1;
    }
    assert!(len >= 12 && len <= LIMIT);
    len
}
const LEN: usize = asset_len();

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { asm!("ud2",options(noreturn)) }
}

#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".entry")]
pub extern "C" fn start() -> ! {
    naked_asm!(
        "push rdi", "push rdx",
        "mov rdi,rsi", "mov rsi,rdx", "mov rdx,rcx",
        "call {render}",
        "pop rsi", "pop rdi", "mov edx,eax",
        "mov eax,1", "syscall", "ud2",
        render = sym render
    )
}

#[cfg(bmo_c_reader)]
#[repr(C)]
struct WadSpan {
    data: *const u8,
    length: usize,
}

#[cfg(bmo_c_reader)]
unsafe extern "C" {
    fn bmo_wad_bind(span: *mut WadSpan, bytes: *const u8, length: usize) -> core::ffi::c_int;
    fn bmo_wad_read(span: *const WadSpan, off: usize, dst: *mut u8, len: usize) -> usize;
}

// El subconjunto C usa exactamente el lector de memoria del motor.
#[cfg(bmo_c_reader)]
fn c_bind() -> bool {
    let mut span = WadSpan {data: core::ptr::null(),length: 0};
    let mut tail = [0x55u8;4];
    unsafe {
        bmo_wad_bind(&mut span, ASSET, LEN) == 1
            && span.data == ASSET && span.length == LEN
            && bmo_wad_read(&span,LEN-1,tail.as_mut_ptr(),4) == 1
            && tail[1] == 0x55 && tail[2] == 0x55 && tail[3] == 0x55
            && bmo_wad_read(&span,usize::MAX,tail.as_mut_ptr(),4) == 0
            && bmo_wad_read(&span,LEN,tail.as_mut_ptr(),1) == 0
    }
}

#[cfg(bmo_c_stdio)]
unsafe extern "C" {
    fn bmo_stdio_probe_begin(bytes: *const u8, length: usize) -> core::ffi::c_int;
    fn bmo_stdio_probe_word(offset: usize, out: *mut u8) -> core::ffi::c_int;
    fn bmo_stdio_probe_end() -> core::ffi::c_int;
}

#[cfg(bmo_c_stdio)]
fn word(at: usize) -> Option<u32> {
    let mut bytes = [0u8;4];
    let ok = unsafe { bmo_stdio_probe_word(at,bytes.as_mut_ptr()) };
    if ok == 1 { Some(u32::from_le_bytes(bytes)) } else { None }
}

#[cfg(not(any(bmo_c_reader,bmo_c_stdio)))]
fn word(at: usize) -> Option<u32> {
    if at > LEN - 4 { return None; }
    // Lectura R/NX, validada antes de formar la direccion.
    Some(u32::from_le(unsafe { ASSET.add(at).cast::<u32>().read_unaligned() }))
}

#[cfg(bmo_c_reader)]
fn word(at: usize) -> Option<u32> {
    let span = WadSpan {data: ASSET,length: LEN};
    let mut bytes = [0u8;4];
    // Solo referencias a la pila privada y un puntero const al activo R/NX.
    let n = unsafe {bmo_wad_read(&span,at,bytes.as_mut_ptr(),4)};
    if n == 4 { Some(u32::from_le_bytes(bytes)) } else { None }
}

fn directory() -> Option<(usize,usize)> {
    if word(0)? != u32::from_le_bytes(*b"IWAD") { return None; }
    let count = word(4)? as usize;
    let at = word(8)? as usize;
    if at < 12 || at > LEN || count == 0 || count > (LEN-at)/16 { return None; }
    Some((at,count))
}

struct Map {
    words: [u32;5],
    vertices: usize,
    lines: usize,
    bounds: [i32;4],
}

fn vertex(pos: usize) -> Option<(i32,i32)> {
    let n = word(pos)?;
    Some((n as i16 as i32,(n>>16) as i16 as i32))
}

fn scan() -> Option<Map> {
    let (at,count) = directory()?;
    let mut map01 = 0usize;
    let mut vertices = 0;
    let mut lines = 0;
    let mut vertex_pos = 0;
    let mut line_pos = 0;
    let mut bounds = [32767,-32768,32767,-32768];
    let mut checksum = 0u32;
    for i in 0..count {
        let entry = at+i*16;
        let pos = word(entry)? as usize;
        let size = word(entry+4)? as usize;
        let name = word(entry+8)?;
        let suffix = word(entry+12)?;
        if pos > LEN || size > LEN-pos { return None; }
        if name == u32::from_le_bytes(*b"MAP0") && suffix == b'1' as u32 && size == 0 {
            map01 = i+1;
        }
        if map01 != 0 && i >= map01 && i-map01 < 10 {
            if name == u32::from_le_bytes(*b"VERT") && suffix == u32::from_le_bytes(*b"EXES") {
                if size == 0 || size%4 != 0 { return None; }
                vertices = size/4;
                vertex_pos = pos;
                for point in (pos..pos+size).step_by(4) {
                    checksum = checksum.rotate_left(1).wrapping_add(word(point)?);
                    let (x,y) = vertex(point)?;
                    bounds = [bounds[0].min(x),bounds[1].max(x),bounds[2].min(y),bounds[3].max(y)];
                }
            }
            if name == u32::from_le_bytes(*b"LINE") && suffix == u32::from_le_bytes(*b"DEFS") {
                if size == 0 || size%14 != 0 { return None; }
                lines = size/14;
                line_pos = pos;
            }
        }
    }
    if map01 == 0 || lines == 0 || vertices == 0 { return None; }
    for i in 0..lines {
        let segment = word(line_pos+14*i)?;
        if (segment as u16 as usize)>=vertices || (segment>>16) as usize>=vertices {
            return None;
        }
    }
    Some(Map{words:[count as u32,(map01-1) as u32,vertices as u32,lines as u32,checksum],
             vertices:vertex_pos,lines:line_pos,bounds})
}

fn plot(map: &Map) -> Option<()> {
    let [left,right,bottom,top] = map.bounds;
    let span = (right-left).max(top-bottom).max(1);
    let project = |n: usize| {
        let (x,y) = vertex(map.vertices+4*n)?;
        Some((160+(x-left)*479/span,60+(top-y)*479/span))
    };
    for i in 0..map.words[3] as usize {
        let segment = word(map.lines+14*i)?;
        let (mut x,mut y) = project(segment as u16 as usize)?;
        let (ex,ey) = project((segment>>16) as usize)?;
        let dx = (x-ex).abs();
        let dy = -(y-ey).abs();
        let sx = if x<ex { 1 } else { -1 };
        let sy = if y<ey { 1 } else { -1 };
        let mut err = dx+dy;
        loop {
            // Bresenham solo interpola los extremos ya acotados al visor.
            unsafe { SCREEN.add((y*800+x) as usize).write(0x66f2cb); }
            if x==ex && y==ey { break; }
            let e = 2*err;
            if e>=dy { err+=dy; x+=sx; }
            if e<=dx { err+=dx; y+=sy; }
        }
    }
    Some(())
}

extern "C" fn render(step: usize, operation: u64, _: i32) -> u32 {
    if (operation == 6 || operation == 7) && step < 475 { return 0; }
    if operation != 8 || step >= 64 { return 1; }
    if step == 0 {
        #[cfg(bmo_c_reader)]
        if !c_bind() { return 1; }
        #[cfg(bmo_c_stdio)]
        if unsafe { bmo_stdio_probe_begin(ASSET,LEN) } != 1 { return 1; }
        let Some(map) = scan() else { return 1; };
        if plot(&map).is_none() { return 1; }
        #[cfg(bmo_c_stdio)]
        if unsafe { bmo_stdio_probe_end() } != 1 { return 1; }
        // Dos pixeles por u32: los 24 bits bajos y los 8 bits altos.
        // El banco lee solo RGB; el supervisor no interpreta el diagnostico.
        for (i,value) in map.words.into_iter().enumerate() {
            unsafe {
                SCREEN.add(2*i).write(value & 0x00ff_ffff);
                SCREEN.add(2*i+1).write(value >> 24);
            }
        }
    }
    0
}
