; Sondas CPL0 sobre la pila BSP. La CPU agrega un qword de error para #GP.
; Los handlers publican RIP y error antes del vector y terminan en HLT.
global early_ud_handler, early_gp_handler

section .text
wake_fault:
    cmp byte [early_fault_probe], 1
    je wake_gp
wake_ud:
    ud2
early_ud_handler:
    xor ecx, ecx
    mov rax, [rsp]
    mov edx, 0x5506                    ; 'U' y vector 6
    jmp early_fault_stop

wake_gp:
    mov ax, 0x40                      ; Indice 8, fuera de la GDT de 7 entradas.
trigger_gp:
    mov ds, ax
    mov al, 'X'                       ; Si regresa, el banco declara fallo.
    jmp early_fault_stop.emit

early_gp_handler:
    mov rcx, [rsp]
    mov rax, [rsp + 8]
    mov edx, 0x470d                    ; 'G' y vector 13
early_fault_stop:
    mov [early_fault_rip], rax
    mov [early_fault_error], rcx
    mov [early_fault_vector], dl
    mov al, dh
.emit:
    out 0xe9, al
.terminal:
    hlt
    jmp .terminal

section .fault_log progbits alloc write align=16
early_fault_rip: dq 0
early_fault_error: dq 0
early_fault_vector: db 0
early_fault_probe: db 0
