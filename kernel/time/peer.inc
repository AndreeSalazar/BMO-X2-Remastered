; BSP, IF=DF=0. Dos marcos de 40+88 bytes separados por 512 bytes.
; RCX, R11 son volatiles. RAX y RDX son el resultado de la puerta.
; Cada pila de usuario se publica con CR3 antes de volver por IRETQ.
%macro save_peer 0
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
%endmacro

%macro read_ticks 0
    lfence
    rdtsc
    lfence
    shl rdx, 32
    or rax, rdx
%endmacro

section .text
wait_peer:
    cmp byte [client_index], 0
    jne dispatch.denied
    test rax, rax
    jnz dispatch.denied
    test rdx, rdx
    jnz dispatch.invalid
    cmp rsi, 1000000000
    ja dispatch.invalid
    test rsi, rsi
    jz dispatch.pending
    cmp byte [peer_phase], 0
    jne dispatch.denied
    mov eax, 1
    push rbx
    cpuid
    pop rbx
    test edx, 1 << 4
    jz stop_client
    read_ticks
    mov [started], rax
    cmp rsi, 4096
    ja .suspend
    ; Espera corta sin cambio de contexto. El limite evita un TSC detenido.
    mov ecx, 65536
.poll:
    read_ticks
    sub rax, [started]
    cmp rax, rsi
    jae .expired
    dec ecx
    jnz .poll
    jmp stop_client
.expired:
    mov [expired_ticks], rax
    jmp dispatch.pending
.suspend:
    save_peer
    mov byte [peer_phase], 1
    mov rax, cr3
    lea rdx, [rax + 9 * 4096 + 7]
    bts rdx, 63
    mov [client_pt + 16], rdx
    mov cr3, rax
    mov byte [client_index], 1
    lea rsp, [stack_top - 512]
    jmp start_sender_fx

signal_peer:
    cmp byte [client_index], 1
    jne dispatch.denied
    cmp byte [peer_phase], 1
    jne dispatch.denied
    cmp rax, 1
    jne dispatch.denied
    cmp rsi, 1
    jne dispatch.invalid
    test rdx, rdx
    jnz dispatch.invalid
    save_peer
    read_ticks
    sub rax, [started]
    mov [signal_ticks], rax
    mov al, 0xff
    out 0x21, al
    mov byte [peer_phase], 2
return_receiver:
    mov rax, cr3
    lea rdx, [rax + 8 * 4096 + 7]
    bts rdx, 63
    mov [client_pt + 16], rdx
    mov cr3, rax
    mov byte [client_index], 0
    lea rsp, [stack_top - 128]
    xor eax, eax
    mov edx, 1
    jmp restore_receiver_fx

resume_sender:
    cmp byte [peer_phase], 2
    jne stop_client
    mov byte [receive_grant + Grant.rights], 0
    mov byte [send_grant + Grant.rights], 0
    mov byte [peer_phase], 3
    lea rsp, [stack_top - 512 - 128]
    xor eax, eax
    xor edx, edx
restore_peer:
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
    ; El plazo tiene prioridad si la senal llego tarde.
    cmp byte [client_index], 0
    jne .sender
    cmp qword [rsp], 0x400143
    jne stop_client
    cmp [signal_ticks], rsi
    jae dispatch.pending
    xor ecx, ecx
    xor r11d, r11d
    iretq
.sender:
    cmp qword [rsp], 0x400166
    jne stop_client
    xor ecx, ecx
    xor r11d, r11d
    iretq

section .clock progbits alloc write align=16
started: dq 0
expired_ticks: dq 0
signal_ticks: dq 0
