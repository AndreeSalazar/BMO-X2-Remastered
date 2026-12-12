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
    mov byte [local_grant + Grant.rights], 0
    mov byte [event_ready], 0
    mov rax, cr3
    lea rdx, [rax + 9 * 4096 + 7]
    bts rdx, 63
    mov [client_pt + 16], rdx
    mov cr3, rax
    mov byte [client_index], 1
    jmp restore_sender_fx
enter_client:
    push 0x1b
    push 0x402ff8
    push 2
    push 0x23
    push 0x400000
clear_client:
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
; Perfil cerrado con dieciseis continuaciones y RSP fijo. IF=DF=0.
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
    je .valid
    cmp rcx, 0x4000fb
    je .valid
    cmp rcx, 0x400116
    je .valid
    cmp rcx, 0x400143
    je .valid
    cmp rcx, 0x400166
    je .valid
    cmp rcx, 0x40017e
    je .valid
    cmp rcx, 0x4001a4
    je .valid
    cmp rcx, 0x4001c2
    je .valid
    cmp rcx, 0x4001df
    jne stop_client
.valid:
    cmp byte [client_index], 0
    je .frame
    sub rsp, 512
    cmp byte [peer_phase], 1
    je sender_frame
.frame:
    push 0x1b
    push r11
    push 2
    push 0x23
    push rcx
.resolve:
    cmp rax, 1
    ja .unknown
    ; La tabla es privada y acotada. RDI nunca se usa como puntero.
    test rdi, rdi
    jz .denied
    lea rcx, [grants]
    lea r11, [grants_end]
.lookup:
    cmp rdi, [rcx + Grant.token]
    je .found
    add rcx, Grant_size
    cmp rcx, r11
    jb .lookup
    jmp .denied
.found:
    mov r11b, [client_index]
    cmp r11b, [rcx + Grant.owner]
    jne .denied
    test eax, eax
    jnz .invoke
    test byte [rcx + Grant.rights], RIGHT_WAIT
    jz .denied
    cmp byte [rcx + Grant.object], PEER
    je wait_peer
    jmp .local
.invoke:
    test byte [rcx + Grant.rights], RIGHT_SIGNAL
    jz .denied
    cmp byte [rcx + Grant.object], PEER
    je signal_peer
.local:
    cmp byte [rcx + Grant.object], LOCAL
    jne .denied
    test rdx, rdx
    jnz .invalid
    test eax, eax
    jz .wait
    cmp rsi, 1
    je .signal
    cmp rsi, 2
    jne .invalid
    test byte [rcx + Grant.rights], RIGHT_REVOKE
    jz .denied
    ; Retirar primero. Solo se recicla el slot local y se reduce a WAIT.
    mov byte [local_grant + Grant.rights], 0
    mov byte [event_ready], 0
    mov r11, [local_grant + Grant.token]
    add r11, 0x10000
    jc .ok
    mov [local_grant + Grant.token], r11
    mov byte [local_grant + Grant.rights], RIGHT_WAIT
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
    xor ecx, ecx
    xor r11d, r11d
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
    xor ecx, ecx
    xor r11d, r11d
    iretq
stop_client:
    mov al, 'X'
    out 0xe9, al
.halt:
    hlt
    jmp .halt
