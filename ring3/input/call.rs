// Una unica continuacion SYSCALL. RCX lleva el selector y RDX es dato o resultado.
#[repr(C)]
pub struct Reply(pub i64, pub u64);

#[unsafe(naked)]
#[unsafe(link_section = ".call")]
pub extern "C" fn request(handle: u64, op: u64, data: u64, selector: u64) -> Reply {
    core::arch::naked_asm!("mov rax,rcx", "syscall", "ret")
}

pub fn expect(actual: Reply, status: i64) {
    if actual.0 != status || actual.1 != 0 {
        unsafe { core::arch::asm!("ud2", options(noreturn)) }
    }
}
