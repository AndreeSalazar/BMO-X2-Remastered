#![no_main]
#![no_std]
#[allow(unused_attributes)]
mod madt;

// El ASM de la sonda CPL3 fija las continuaciones SYSCALL y el acceso retirado.
// Pila inicial 0x402ff0, alineada antes de llamar a Rust.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".start")]
pub unsafe extern "C" fn start() -> ! {
    core::arch::naked_asm!(
        "call {inventory}",
        "test rax,rax",
        "jz 2f",
        "mov [0x402000],rax",
        "movq xmm0,rax",
        "mov eax,1",
        "mov edi,0x10004",
        "mov esi,2",
        "xor edx,edx",
        "syscall",
        "test rax,rax",
        "jnz 2f",
        "mov eax,1",
        "syscall",
        "cmp rax,-2",
        "jne 2f",
        // Armar, cancelar y recoger la cancelacion exactamente una vez.
        "mov edi,0x10005",
        "mov eax,1",
        "mov esi,1",
        "syscall",
        "test rax,rax",
        "jnz 2f",
        "mov eax,1",
        "mov esi,2",
        "syscall",
        "test rax,rax",
        "jnz 2f",
        "call {work}",
        "syscall",
        "mov [0x402008],rax",
        "cmp rax,-5",
        "jne 2f",
        "xor eax,eax",
        "syscall",
        "mov [0x402010],rax",
        "cmp rax,-2",
        "jne 2f",
        "mov edi,0x20005",
        "xor eax,eax",
        "syscall",
        "test rax,rax",
        "jnz 2f",
        "movq [0x402018],xmm0",
        "cmp rdx,1",
        "jne 2f",
        "mov rax,[0x404000]",
        "2: ud2",
        inventory = sym inventory,
        work = sym work,
    )
}

// B recibe la misma VA con otra pila. Prueba el token aun vivo de A.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".peer")]
pub unsafe extern "C" fn peer() -> ! {
    core::arch::naked_asm!(
        "movq [0x402010],xmm0",
        "pcmpeqd xmm0,xmm0",
        "cmp qword ptr [0x402000],0",
        "jne 2f",
        "mov qword ptr [0x402000],0xb002",
        "mov eax,1",
        "mov edi,0x10004",
        "mov esi,2",
        "xor edx,edx",
        "syscall",
        "mov [0x402008],rax",
        "cmp rax,-2",
        "jne 2f",
        "mov rax,[0x404000]",
        "2: ud2",
    )
}

// A calcula una secuencia acotada sin ceder. El banco recalcula su resultado.
#[unsafe(naked)]
#[unsafe(link_section = ".work")]
unsafe extern "C" fn work() {
    core::arch::naked_asm!(
        "mov ecx,0x1000000",
        "mov eax,7",
        "2: imul eax,eax,1664525",
        "add eax,1013904223",
        "dec ecx",
        "jnz 2b",
        "mov [0x402020],rax",
        "xor eax,eax",
        "xor esi,esi",
        "ret",
    )
}

// Nueva instancia sin handles. El reloj interrumpe el bucle sin llamadas.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".worker")]
pub unsafe extern "C" fn worker() -> ! {
    core::arch::naked_asm!(
        "movq [0x402008],xmm0",
        "pcmpeqd xmm0,xmm0",
        "2: inc r12",
        "mov [0x402018],r12",
        "movq [0x402020],xmm0",
        // R15 queda reservado en esta sonda. Al bloquearse A, probar su pagina retirada.
        "test r15,r15",
        "jz 2b",
        "mov rax,[0x404000]",
        "ud2",
    )
}

extern "C" fn inventory() -> u64 {
    // Prestamo inicial exclusivo de este perfil. Se extingue antes de WAIT.
    let data = unsafe { core::slice::from_raw_parts(0x404000 as *const u8, 4096) };
    let size = u32::from_le_bytes([data[4], data[5], data[6], data[7]]) as usize;
    let Some(table) = data.get(..size) else {
        return 0;
    };
    let Ok(map) = madt::parse(table) else {
        return 0;
    };
    if map.unparsed != 0 || map.lapic != 0xfee00000 {
        return 0;
    }
    (map.enabled as u64)
        | (map.controllers as u64) << 8
        | (map.isa[0].map_or(0, |r| r.gsi) as u64) << 16
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe {
        core::arch::asm!("ud2", options(noreturn));
    }
}
