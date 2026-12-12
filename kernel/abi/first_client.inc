; Solo BSP, IF=DF=0, RSP=stack_top. Marco de 40 bytes, sin retorno.
; El destino es fijo y verificado en el ELF. Solo la primera instancia recibe un evento.
section .text
prepare_client:
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x80000001
    jb stop_client
    mov eax, 0x80000001
    cpuid
    test edx, 1 << 11
    jz stop_client
    mov ecx, 0xc0000081                ; STAR, CS=8 y SS=16.
    xor eax, eax
    mov edx, 8
    wrmsr
    mov ecx, 0xc0000082                ; LSTAR.
    lea rax, [dispatch]
    mov rdx, rax
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084                ; FMASK, quitar TF/IF/DF/NT/AC.
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    mov ecx, 0xc0000080
    rdmsr
    bts eax, 0
    wrmsr
    jmp enter_client

; Primer #PF de usuario. Solo la PT de usuario tiene ventana supervisora.
; La segunda pila ya viene limpia del ELF. Recargar CR3 antes de publicar.
replace_client:
    mov byte [event_revoked], 1
    mov byte [event_ready], 0
    mov rax, cr3
    lea rdx, [rax + 9 * 4096 + 7]
    bts rdx, 63
    mov [client_pt + 16], rdx
    mov cr3, rax
    mov byte [client_index], 1
    lea rsp, [stack_top]
enter_client:
    push 0x1b
    push 0x402ff8
    push 2
    push 0x23
    push 0x400000
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
    xor esi, esi
    xor edi, edi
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

; SYSCALL entrega RCX=retorno y R11=flags. No tocar la pila del cliente.
; Perfil cerrado con ocho continuaciones y RSP fijo. IF=DF=0.
; Solo se alteran RAX/RDX (resultado) y RCX/R11 (ABI).
dispatch:
    mov r11, rsp
    lea rsp, [stack_top]
    cmp r11, 0x402ff0
    jne stop_client
    cmp rcx, 0x40000e
    je .valid
    cmp rcx, 0x40002e
    je .valid
    cmp rcx, 0x400051
    je .valid
    cmp rcx, 0x40006f
    je .valid
    cmp rcx, 0x40008d
    je .valid
    cmp rcx, 0x4000a5
    je .valid
    cmp rcx, 0x4000c3
    je .valid
    cmp rcx, 0x4000db
    jne stop_client
.valid:
    push 0x1b
    push r11
    push 2
    push 0x23
    push rcx
    cmp rax, 1
    ja .unknown
    ; Un evento, slot 1, generacion 1. Sin delegacion ni reutilizacion.
    cmp rdi, 0x10001
    jne .denied
    cmp byte [client_index], 0
    jne .denied
    cmp byte [event_revoked], 0
    jne .denied
    test rdx, rdx
    jnz .invalid
    test eax, eax
    jz .wait
    cmp rsi, 1
    je .signal
    cmp rsi, 2
    jne .invalid
    mov byte [event_revoked], 1
    jmp .ok
.signal:
    mov byte [event_ready], 1
    jmp .ok
.wait:
    test rsi, rsi
    jnz .invalid
    cmp byte [event_ready], 1
    jne .pending
    mov edx, 1
.ok:
    xor eax, eax
    iretq
.pending:
    mov rax, -4
    jmp .error
.invalid:
    mov rax, -3
    jmp .error
.denied:
    mov rax, -2
    jmp .error
.unknown:
    mov rax, -1
.error:
    xor edx, edx
    iretq
stop_client:
    mov al, 'X'
    out 0xe9, al
.halt:
    hlt
    jmp .halt
