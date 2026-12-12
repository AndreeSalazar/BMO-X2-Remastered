// Una unica continuacion SYSCALL. RCX lleva el selector y RDX es dato o resultado.
#[repr(C)]
pub struct Reply(pub i64, pub u64);

#[unsafe(naked)]
#[unsafe(link_section = ".call")]
pub extern "C" fn request(handle: u64, op: u64, data: u64, selector: u64) -> Reply {
    core::arch::naked_asm!("mov rax,rcx", "syscall", "ret")
}

// Solo la variante de carga activa este trabajo acotado. TSC no da
// derechos ni mide plazos del kernel. XMM0 y R10 deben sobrevivir al relevo.
pub fn work(tag: u64, cycles: u64) {
    // Pila privada, indicador reservado por el banco. Sin escrituras externas.
    if unsafe { core::ptr::read_volatile(0x402050 as *const u8) } == 0 {
        return;
    }
    let check: u64;
    // RDTSC disponible en qemu64. 64 millones de iteraciones como tope.
    unsafe {
        core::arch::asm!(
            "movq xmm0, r10",
            "rdtsc", "mov r8d, eax",
            "2:", "pause", "rdtsc", "sub eax, r8d", "cmp eax, r9d",
            "jae 3f", "dec ecx", "jnz 2b", "ud2",
            "3:", "movq rax, xmm0", "cmp rax, r10", "je 4f", "ud2", "4:",
            in("r10") tag, in("r9") cycles, inout("ecx") 64_000_000u32 => _,
            out("rax") check, out("rdx") _, out("r8") _, out("xmm0") _,
            options(nostack, nomem)
        )
    }
    if check != tag {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
}

pub fn expect(actual: Reply, status: i64) {
    if actual.0 != status || actual.1 != 0 {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
}
