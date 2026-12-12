; BSP, IF=DF=0, sin llamadas. Conserva RSP. Destruye RAX, RCX, RDX,
; RDI, R8, R12-R14 y flags aritmeticos. R12=CR3 previo, R14=base fisica.
; Perfil fijo Limine, imagen contigua de quince paginas bajo 4 GiB.
%define IMAGE_PA 8
%define IMAGE_VA 16
%define PAGE 4096
section .text
install_paging_root:
    mov r12, cr3
    test r12w, 0xfff
    jnz .bad_map
    mov rax, cr4
    test eax, (1 << 17) | (1 << 12) | (1 << 7) ; PCIDE, LA57, PGE.
    jnz .bad_map
    mov rax, cr0
    test eax, 1 << 16                         ; WP.
    jz .bad_map
    mov ecx, 0xc0000080                       ; EFER.
    rdmsr
    test eax, 1 << 11                         ; NXE.
    jz .bad_map

    mov r8, [executable_address_response]
    test r8, r8
    jz .bad_map
    lea rax, [_start]
    cmp rax, [r8 + IMAGE_VA]
    jne .bad_map
    mov r14, [r8 + IMAGE_PA]
    test r14w, PAGE - 1
    jnz .bad_map
    test r14, r14
    jz .bad_map
    mov eax, 0xffff1000
    cmp r14, rax
    ja .bad_map
    mov rax, r12
    sub rax, r14
    cmp rax, 15 * PAGE
    jb .bad_map

    lea rdi, [paging_root]
    xor eax, eax
    mov ecx, 7 * 512
    rep stosq
    lea r13, [r14 + 5 * PAGE]
    lea rax, [r13 + PAGE + 3]
    mov [paging_root + 511 * 8], rax
    add rax, PAGE
    mov [paging_pdpt + 510 * 8], rax
    add rax, PAGE
    mov [paging_pd], rax

    ; Solo codigo RX. Datos y pilas RW/NX, guardas 2, 4 y 6 ausentes.
    lea rax, [r14 + 1]
    mov [paging_pt], rax
    bts rax, 63
    add rax, PAGE + 2
    mov [paging_pt + 1 * 8], rax
    add rax, PAGE
    mov [paging_pt + 5 * 8], rax
    add rax, PAGE
    mov [paging_pt + 3 * 8], rax
    add rax, PAGE
    mov [paging_pt + 7 * 8], rax
    ; Rama de usuario 0x400000 RX, guarda y pila 0x402000 RW/NX.
    lea rax, [r14 + 9 * PAGE + 7]
    mov [paging_root], rax
    add rax, PAGE
    mov [client_pdpt], rax
    add rax, PAGE
    mov [client_pd + 2 * 8], rax
    add rax, PAGE - 2
    mov [client_pt], rax
    bts rax, 63
    add rax, PAGE + 2
    mov [client_pt + 2 * 8], rax
    ; Ventana supervisora RW/NX solo sobre la PT de usuario.
    sub rax, 2 * PAGE + 4
    mov [paging_pt + 11 * 8], rax
    mov cr3, r13
    jmp install_early_tables
.bad_map:
    mov al, 'M'
    out 0xe9, al
.halt:
    hlt
    jmp .halt
