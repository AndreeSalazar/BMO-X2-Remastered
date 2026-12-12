; #UD desde CPL0, sin codigo de error ni IST. La CPU guarda cinco
; qwords en la pila BSP. El manejador publica RIP y luego el vector.
global early_ud_handler, wake_ud

section .text
wake_ud:
    ud2
early_ud_handler:
    mov rax, [rsp]
    mov [early_fault_rip], rax
    mov byte [early_fault_vector], 6
    mov al, 'U'
    out 0xe9, al
.terminal:
    hlt
    jmp .terminal

section .fault_log progbits alloc write align=16
early_fault_rip: dq 0
early_fault_vector: db 0
