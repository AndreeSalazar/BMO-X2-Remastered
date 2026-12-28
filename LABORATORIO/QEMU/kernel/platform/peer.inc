; Dos espacios fijos, un BSP, IF=0. CR4 sin PCID ni PGE.
; A queda suspendido bajo su marco IRETQ (40+88 B), B usa otra ventana.
start_peer:
    push rbx
    push rbp
    push rsi
    push rdi
    push r8
    push r9
    push r10
    push r12
    push r13
    push r14
    push r15
    fxsave64 [peer_fx]
    fxrstor64 [clean_fx]
    mov rax, cr3
    lea rdx, [rax+12*PAGE+7]
    mov [client_pd+16], rdx
    mov cr3, rax
    mov byte [owner], 2
    lea rsp, [stack_top-512]
    push 0x1b
    push 0x402ff0
    push 2
    push 0x23
    push 0x400800
    jmp clear_user

peer_call:
    cmp byte [wait_state], 0
    jne fatal
    cmp byte [running], 0
    jne fatal
    cmp rcx, 0x400837
    jne fatal
    test rdx, rdx
    jnz fatal
    lea rsp, [stack_top-512]
    push 0x1b
    push r11
    push 2
    push 0x23
    push rcx
    jmp dispatch.release

; IST1 valido y lectura de SNAP ausente. B se retira sin ceder su pila en esta ruta.
peer_fault:
    cmp byte [wait_state], WAIT_WORKER
    je worker_page
    cmp qword [rsp+8], 0x400845
    jne fatal
    cmp qword [snapshot_grant+8], 0x40401
    jne fatal
    mov rax, cr3
    lea rdx, [rax+6*PAGE+7]
    mov [client_pd+16], rdx
    mov cr3, rax
    mov byte [owner], 1
    mov byte [peer_done], 1
    fxrstor64 [peer_fx]
    lea rsp, [stack_top-128]
    pop r15
    pop r14
    pop r13
    pop r12
    pop r10
    pop r9
    pop r8
    pop rdi
    pop rsi
    pop rbp
    pop rbx
    xor edx, edx
    jmp dispatch.resume_release
