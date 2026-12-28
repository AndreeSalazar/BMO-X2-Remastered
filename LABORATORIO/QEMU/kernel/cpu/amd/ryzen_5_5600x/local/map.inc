; Q35 TCG. R8D LAPIC y R9 registro propio permanecen fijos. IF=DF=0.
; Antes de publicar, BSP construye las cuatro tablas privadas en BSS cero.
check_local:
%ifndef AMD_BOARD
    bt r10d, 31
    jnc .bad
%endif
    mov rax, cr0
    bt eax, 16
    jnc .bad
    test al, 12
    jnz .bad
    mov rax, cr4
    test eax, (1<<17)|(1<<12)|(1<<7)|(1<<18)
    jnz .bad
    or eax, 0x600
    mov cr4, rax
    mov ecx, 0xc0000080
    rdmsr
    bt eax, 11
    jnc .bad
    mov ecx, 0x277
    rdmsr
%ifdef AMD_BOARD
    and eax, 0xff0000ff
    cmp eax, 6
%else
    shr eax, 24
%endif
    jnz .bad
    mov ecx, 0x1b
    rdmsr
    test edx, edx
    jnz .bad
    mov [r9+CPU_FLAGS], eax
    test r8d, r8d
    jz .bsp
    cmp eax, 0xfee00800
    jne .bad
    jmp local_tables
.bad:
    jmp sample.bad
.bsp:
    cmp eax, 0xfee00900
    jne .bad
    mov rsi, [exec_response]
    test rsi, rsi
    jz .bad
    test sil, 7
    jnz .bad
    cmp rsi, -24
    ja .bad
    cmp qword [rsi], 0
    jne .bad
    lea rax, [_start]
    cmp [rsi+16], rax
    jne .bad
    mov rbx, [rsi+8]
    test bx, PAGE-1
    jnz .bad
    cmp rbx, 0x100000
    jb .bad
%ifdef AMD_PAIR
%ifdef AMD_BOARD
    mov eax, 0xfed00000-28*PAGE
    cmp rbx, rax
%else
%ifdef AMD_SURFACE
    cmp rbx, 128*1024*1024-29*PAGE
%else
    cmp rbx, 128*1024*1024-28*PAGE
%endif
%endif
%else
    cmp rbx, 128*1024*1024-17*PAGE
%endif
    ja .bad
    lea rax, [rbx+13*PAGE]
    mov [root_pa], rax
    add rax, PAGE+3
    mov [root+511*8], rax
    add rax, PAGE
    mov [pdpt+510*8], rax
    add rax, PAGE
    mov [pd], rax
    lea rax, [rbx+1]
    mov [pt], rax
    bts rax, 63
    add rax, 2
    lea rdi, [pt+8]
%ifdef AMD_PAIR
    mov ecx, 23
%else
    mov ecx, 16
%endif
.page:
    add rax, PAGE
    stosq
    loop .page
    lea rsi, [pt+8]
    lea rdi, [pt+32*8]
    mov ecx, THREADS
.stacks:
    lodsq
    stosq
    add rdi, 8
    loop .stacks
%ifdef AMD_PAIR
    jmp pair_map
%else
    mov rax, [pt+8]
    and al, 0xfd
    mov [pt+20*8], rax
    mov rax, 0x80000000fee0001b
    mov [pt+18*8], rax
    mov rax, 0x80000000fed0001b
    mov [pt+19*8], rax
    mov al, 0xff
    out 0xa1, al
    out 0x21, al
    jmp release
%endif
