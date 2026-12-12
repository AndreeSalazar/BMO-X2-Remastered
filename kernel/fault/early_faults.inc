; Sondas CPL0. #UD y #GP usan la pila BSP. #PF entra por IST1 y #DF por IST2.
; Publicar RIP, error y direccion antes del vector. Terminar en HLT.
global early_df_handler, early_ud_handler, early_gp_handler, early_pf_handler

section .text
wake_fault:
    cmp byte [early_fault_probe], 5
    je init_fx
    cmp byte [early_fault_probe], 1
    je wake_gp
    cmp byte [early_fault_probe], 2
    je wake_pf
    cmp byte [early_fault_probe], 3
    jne wake_ud
    ; #GP sin espacio para el marco. La guarda provoca #PF al guardar el marco.
    lea rsp, [stack_bottom]
    jmp wake_gp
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
    lea rax, [stack_bottom - 8]       ; Guarda de la pila BSP.
trigger_pf:
    mov rax, [rax]
    mov al, 'X'
    jmp early_fault_stop.emit

early_pf_handler:
    mov rsi, cr2
    mov rcx, [rsp]
    mov rax, [rsp + 8]
    mov edx, 0x500e                    ; 'P' y vector 14
    jmp early_fault_stop

early_df_handler:
    xor esi, esi
    mov rcx, [rsp]
    mov rax, [rsp + 8]                ; RIP de #DF solo para diagnostico.
    mov edx, 0x4408
early_fault_stop:
    mov [early_fault_rip], rax
    mov [early_fault_error], rcx
    mov [early_fault_address], rsi
    mov [early_fault_vector], dl
    cmp byte [spin_probe], 3
    je near domain_fault
    cmp dl, 14
    jne near sender_exception
    cmp qword [rsp + 16], 0x23
    jne .marker
    jmp near domain_route
.marker:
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
client_index: db 0
event_ready: db 0
spin_probe: db 0
peer_phase: db 0
sender_vector: db 0xff             ; El vector 0 es #DE.
