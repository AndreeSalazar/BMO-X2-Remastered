; Sondas CPL0. #UD y #GP usan la pila BSP. #PF entra por IST1.
; Publicar RIP, error y direccion antes del vector. Terminar en HLT.
global early_ud_handler, early_gp_handler, early_pf_handler

section .text
wake_fault:
    cmp byte [early_fault_probe], 1
    je wake_gp
    cmp byte [early_fault_probe], 2
    je wake_pf
wake_ud:
    ud2
early_ud_handler:
    xor ecx, ecx
    xor esi, esi
    mov rax, [rsp]
    mov edx, 0x5506                    ; 'U' y vector 6
    jmp early_fault_stop

wake_gp:
    mov ax, 0x48                      ; Indice 9, fuera de la GDT de 9 entradas.
trigger_gp:
    mov ds, ax
    mov al, 'X'                       ; Si regresa, el banco declara fallo.
    jmp early_fault_stop.emit

early_gp_handler:
    xor esi, esi
    mov rcx, [rsp]
    mov rax, [rsp + 8]
    mov edx, 0x470d                    ; 'G' y vector 13
    jmp early_fault_stop

wake_pf:
    mov eax, 0x1000                  ; Pagina baja ausente en la entrega probada.
trigger_pf:
    mov rax, [rax]
    mov al, 'X'
    jmp early_fault_stop.emit

early_pf_handler:
    mov rsi, cr2
    mov rcx, [rsp]
    mov rax, [rsp + 8]
    mov edx, 0x500e                    ; 'P' y vector 14
early_fault_stop:
    mov [early_fault_rip], rax
    mov [early_fault_error], rcx
    mov [early_fault_address], rsi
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
early_fault_address: dq 0
early_fault_vector: db 0
early_fault_probe: db 0
