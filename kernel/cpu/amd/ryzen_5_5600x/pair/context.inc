; Tras calibrar, BSP autoriza el inicio. Solo dos LAPIC pueden entrar.
; IF=0. R8D LAPIC, R9 estado, R10 xAPIC. GPR volatiles. Pila hasta 40 B.
task_start:
    jmp rendezvous
start_service:
    cmp byte [r9+RELOADED], 1
    jne .initial
    cmp dword [slots+EPOCH], SECOND
    jne unexpected
.initial:
    mov rax, [root_pa]
    lea rbx, [gate_a]
    cmp r8d, 2
    je .root
    cmp r8d, 4
    jne unexpected
    add rax, 7*PAGE
    lea rbx, [gate_b]
.root:
    mov cr3, rax
    mov ecx, 0xc0000081
    xor eax, eax
    mov edx, 8
    wrmsr
    inc ecx
    mov rax, rbx
    mov rdx, rbx
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    mov ecx, 0xc0000080
    rdmsr
    bts eax, 0
    wrmsr
    lea edi, [r8+0x10000]
    lea esi, [r8+0x20000]
    add edi, [slots+EPOCH]
    add esi, [slots+EPOCH]
    mov [r9+TOKEN], rdi
    mov [r9+FINISH], rsi
%ifdef AMD_SURFACE
    lea eax, [rsi+0x10000]
    mov [r9+SURFACE_KEY], eax
%endif
%ifdef AMD_BOARD
    mov eax, [abs REF]
    mov [r9+ENTERED], rax
%else
    mov rax, [abs REF]
    mov [r9+ENTERED], rax
    add rax, 50000000
    mov [r9+UNTIL], rax
%endif
    mov dword [r9+ACCESS], 0x01030001
    mov byte [r9+ACTIVE], 1
    call arm_timer
    push 0x2b
    push 0x402ff8
    push 0x202
    push 0x33
    push 0x400010
    xor eax, eax
    xor ebx, ebx
%ifdef AMD_DISPATCH
    ; Dos escalares informativos. Solo RDI y RSI transportan autoridad.
    mov ecx, r8d
    movzx edx, byte [slots+LAUNCH]
%else
    xor ecx, ecx
    xor edx, edx
%endif
    xor ebp, ebp
    xor r8d, r8d
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
    xor r14d, r14d
    xor r15d, r15d
    iretq

; RBP apunta al marco IST3. IF=0. Aceptar solo el dominio activo.
user_frame:
    cmp byte [r9+ACTIVE], 1
    jne unexpected
    cmp qword [rbp+32], 0x2b
    jne bad_frame
    mov rax, [rbp]
    sub rax, 0x400000
    cmp rax, user_end-user_image
    jae bad_frame
    mov rax, [rbp+16]
    ; RF pertenece al marco de entrega. No restaurarlo en el cliente.
    and dword [rbp+16], 0xfffeffff
    and eax, 0xfffef728
    cmp eax, 0x200
    jne bad_frame
    cmp byte [r9+ARMED], 1
    jne unexpected
    mov rax, [rbp+24]
    test al, 7
    jnz bad_frame
    sub rax, CALL_SP
    cmp rax, USER_DEPTH
    ja bad_frame
    add rax, CALL_SP
    jmp local_irq.stack

; Desalojar al servicio, ceder un pulso al supervisor y restaurar.
; Estado suspendido fuera de IST3. IF solo en sleep_once.
switch_out:
    mov rax, [rbp]
    mov [r9+USER_IP], rax
    mov rax, [rbp+24]
    mov [r9+USER_SP], rax
    fxsave64 [r9+FX]
    fxrstor64 [r9+FX_B]
    mov rsi, rsp
    lea rdi, [r9+CTX_A]
    mov ecx, 20
    rep movsq
    mov rsp, [r9+STACK_PTR]
    mov ax, 16
    mov ss, ax
    inc dword [r9+SLICES]
    call sleep_once
    check_session rax, eax
    call arm_timer
    fxrstor64 [r9+FX]
    lea rsp, [r9+CTX_A]
restore_gpr:
    pop rax
    pop rcx
    pop rdx
    pop rbx
    pop rbp
    pop rsi
    pop rdi
%assign n 8
%rep 8
    pop r%+n
%assign n n+1
%endrep
    iretq
