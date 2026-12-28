; IF=DF=0, BSP. Tras CR3 limpiar el pool antes de toda publicacion.
publish_root:
    mov cr3, r13
    mov rdi, POOL
    xor eax, eax
    mov ecx, 4*PAGE/8
    rep stosq
    jmp install_early_tables

; Tras calibrar xAPIC. El gestor solo recibe su fabrica. Sin punteros de CPL0.
domain_launch:
    fxrstor64 [abs FX]
    mov ecx, 0xc0000081
    xor eax, eax
    mov edx, 8
    wrmsr
    inc ecx
    lea rax, [dispatch]
    mov rdx, rax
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
    mov rax, [abs HPET+0xf0]
    add rax, 500000000
    jc domain_stop
    mov [session_end], rax
    mov rdi, [domain_handle]
    xor esi, esi
    mov al, 'M'
    out 0xe9, al
enter_user:
    push 0x1b
    push 0x402ff8
    push 0x202
    push 0x23
    push 0x400010
    xor eax, eax
    xor ecx, ecx
    xor edx, edx
    xor ebx, ebx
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

; RBX=indice 0 o 1, RBP=slot validado. No hay llamadas ni reentrada.
; La pila del gestor queda suspendida en stack_top-128.
run_worker:
    cmp qword [rbp+Slot.full], 1
    jne busy
    fxsave64 [abs FX+512]
    mov rax, [abs HPET+0xf0]
    add rax, 8*QUANTUM
    jc domain_stop
    mov [deadline], rax
    lea ecx, [rbx+1]
    mov [owner], rcx
    shl ecx, 9
    lea rsp, [stack_top]
    sub rsp, rcx
    mov [current_top], rsp
    mov rax, cr3
    lea rdx, [rax+9*PAGE+5]
    mov [client_pt], rdx
    mov rdx, rbx
    shl edx, 13
    add rdx, [pool_pa]
    or dl, 7
    bts rdx, 63
    mov [client_pt+16], rdx
    add rdx, PAGE-2
    mov [client_pt+32], rdx
    mov qword [client_pt+40], 0
    mov cr3, rax
    mov rdx, [rbp+Slot.word]
    cmp qword [rbp+Slot.started], 0
    jne .resume
    mov qword [rbp+Slot.started], 1
    fxrstor64 [abs FX]
.initial:
    mov rdi, [rbp+Slot.reply]
    mov rsi, rdx
    jmp enter_user
.resume:
    fxrstor64 [rcx+FX+512]
    sub rsp, 128
    xor eax, eax
    jmp return_user

; Reconstruir el mapa del gestor solo desde el estado supervisor.
; R8=status, R9=dato. RAX,RCX,RDX,RDI volatiles.
restore_manager:
    mov rax, cr3
    lea rdx, [rax+7*PAGE+5]
    mov [client_pt], rdx
    add rdx, PAGE+2
    bts rdx, 63
    mov [client_pt+16], rdx
    lea rdi, [client_pt+32]
    lea rcx, [slots]
    mov rdx, [pool_pa]
    add rdx, PAGE+7
    bts rdx, 63
    cmp qword [rcx+Slot.meta], META_CHANNEL
    je .first
    xor edx, edx
.first:
    mov [rdi], rdx
    xor edx, edx
    cmp qword [rcx+Slot_size+Slot.meta], META_CHANNEL
    jne .second
    mov rdx, [pool_pa]
    add rdx, 3*PAGE+7
    bts rdx, 63
.second:
    mov [rdi+8], rdx
    mov cr3, rax
    mov qword [owner], 0
    mov qword [current_top], H+4*PAGE
    mov qword [deadline], 0
    fxrstor64 [abs FX+512]
    lea rsp, [stack_top-128]
    mov rax, r8
    mov rdx, r9
return_user:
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
    xor ecx, ecx
    xor r11d, r11d
    iretq
