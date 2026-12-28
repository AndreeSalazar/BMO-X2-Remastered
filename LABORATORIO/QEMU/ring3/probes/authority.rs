#![no_std]

// Unico cliente de esta variante. La pagina de casos permanece RX.
// Cada fila representa RAX, RDI, RSI y RDX completos.
const LOCAL: u64 = 0x10001;
const NEXT: u64 = 0x20001;
const HIGH: u64 = 1 << 32;
const PENDING: [u64; 4] = [0, LOCAL, 0, 0];
const SIGNAL: [u64; 4] = [1, LOCAL, 1, 0];
const REVOKE: [u64; 4] = [1, LOCAL, 2, 0];

static CASES: [[u64; 4]; 32] = [
    PENDING,
    [1, 0, 1, 0],
    [1, u64::MAX, 1, 0],
    [1, 1, 1, 0],
    [1, HIGH | LOCAL, 1, 0],
    [1, NEXT, 1, 0],
    [1, 0x10002, 1, 0], // Receptor sin SIGNAL.
    [1, 0x20002, 1, 0], // Emisor ajeno.
    [1, 0x10003, 1, 0], // Handle de otro perfil.
    [HIGH | 1, LOCAL, 1, 0],
    [2, LOCAL, 1, 0],
    [1, LOCAL, 0, 0],
    [1, LOCAL, HIGH | 1, 0],
    [1, LOCAL, HIGH | 2, 0],
    [1, LOCAL, 1, HIGH],
    [1, LOCAL, 2, 1],
    [0, LOCAL, 0, HIGH],
    PENDING,
    SIGNAL,
    [1, LOCAL, 2, HIGH], // No debe borrar la senal ni cambiar el token.
    [1, 0x10002, 2, 0],
    PENDING, // Ahora debe responder listo.
    REVOKE,
    SIGNAL,
    REVOKE,
    PENDING,
    [1, NEXT, 1, 0],
    [1, NEXT, 2, 0],
    [1, NEXT | HIGH, 1, 0],
    [0, LOCAL | HIGH, 0, 0],
    [0, NEXT, 0, 1],
    [0, NEXT, 0, 0],
];

// Reutilizar una continuacion ya admitida por la puerta (0x40002e).
// RSP termina en 0x402ff0. Las respuestas ocupan 512 bytes desde
// 0x402100. #UD final permite inspeccionar la tabla sin reciclarla.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".authority")]
pub extern "C" fn authority_entry() -> ! {
    core::arch::naked_asm!(
        "push rax",
        "lea r8, [rip + {cases}]",
        "mov r9d, 0x402100",
        "mov r10d, {count}",
        "2:",
        "mov rax, [r8]",
        "mov rdi, [r8 + 8]",
        "mov rsi, [r8 + 16]",
        "mov rdx, [r8 + 24]",
        "add r8, 32",
        ".org 44, 0x90",
        "syscall",
        "mov [r9], rax",
        "mov [r9 + 8], rdx",
        "add r9, 16",
        "dec r10d",
        "jnz 2b",
        "ud2",
        cases = sym CASES,
        count = const CASES.len(),
    )
}
