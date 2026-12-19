; Entrada SysV CPL3 del candidato. RDI=IWAD, RSI=bytes, RSP del cargador.
bits 64
default rel
section .text.entry progbits alloc exec nowrite align=16
global _start
extern bmo_doom_boot
_start:
    and rsp, -16
    call bmo_doom_boot
    ud2
section .note.GNU-stack noalloc noexec nowrite progbits
