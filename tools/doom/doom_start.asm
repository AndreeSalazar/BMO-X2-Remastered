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
%ifdef BMO_DOOM_AUDIO_STALL
; Entrada dedicada del banco. La unica salida del bucle es el IRQ de reloj.
global bmo_doom_stall_enter, bmo_doom_stall_dispatch
extern bmo_doom_stall_worker, __doom_stack_start
times 0x10-($-$$) db 0x90
bmo_doom_stall_enter:
    jmp short bmo_doom_stall_enter
times 0x30-($-$$) db 0x90
bmo_doom_stall_dispatch:
    push r12
    mov r12, rsp
    lea rsp, [__doom_stack_start+0x4000]
    cmp rsp, r12
    jae .bad
    mov rdi, r12
    mov rsi, rsp
    call bmo_doom_stall_worker
    mov rsp, r12
    pop r12
    ret
.bad:
    ud2
%endif
section .note.GNU-stack noalloc noexec nowrite progbits
