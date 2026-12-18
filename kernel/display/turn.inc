; IF=DF=0. RSP=KSP. Cada entrada recibe una clave nueva y una pila vacia.
next_block:
    lea rdi, [tile_page]
    mov ecx, 512
    xor eax, eax
    rep stosq
    mov rax, [physical]
    add rax, 18*PAGE+7
    bts rax, 63
    jmp enter
read_block:
    mov rax, [physical]
    add rax, 19*PAGE+7
    bts rax, 63
    frame_list low_pt, 32
.grant:
    stosq
    add rax, PAGE
    loop .grant
    sub rax, (FRAME_PAGES+1)*PAGE+2
enter:
    mov [low_pt+16*8], rax
    mov rax, cr3
    mov cr3, rax
    lea rdi, [user_stack]
    mov ecx, 512
    xor eax, eax
    rep stosq
    mov esi, [serial]
    cmp esi, TURNS
    jae invalid
    mov edx, esi
    and edx, 1
    add edx, DRAW
    lea edi, [rsi+0x10001]
    mov [token], rdi
    shr esi, 1
    mov ecx, [scroll]
    push 0x1b
    push USP
    push 0x202
    push 0x23
    push USER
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

; LSTAR con FMASK. Nunca usar la pila del remitente. No hay SYSRET.
gate:
    mov r11, rsp
    mov rsp, KSP
    cmp rcx, USER+27
    jne invalid
    cmp r11, USP
    jne invalid
    cmp rax, 1
    jne invalid
    test rdi, rdi
    jz invalid
    cmp [token], rdi
    jne invalid
    test rdx, rdx
    jnz invalid
    cmp rsi, 4
    je cancelled
    mov ecx, [serial]
    cmp ecx, TURNS
    jae invalid
    and ecx, 1
    add ecx, DRAW
    cmp rsi, rcx
    jne invalid
    xor eax, eax
    mov [token], rax
    mov [low_pt+16*8], rax
    cmp esi, DRAW
    je .flush
    frame_list low_pt, 32
    rep stosq
.flush:
    mov rax, cr3
    mov cr3, rax
    inc dword [serial]
    cmp dword [serial], TURNS
    je complete
    cmp esi, DRAW
    je read_block
    jmp next_block
cancelled:
    mov al, 'C'
    jmp retire
invalid:
    mov al, 'D'
    jmp retire
fault:
    mov al, 'X'
    jmp retire
page_fault:
    mov al, 'P'
    jmp retire
expired:
    mov al, 'T'
    jmp retire
complete:
    mov al, 'S'
