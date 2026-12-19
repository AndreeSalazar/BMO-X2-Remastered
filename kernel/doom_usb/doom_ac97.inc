; Variante Q35 TCG de un clip. Ni puerto ni PA provienen de CPL3.
%define AC_CFG 0x8000d800
%define AC_RID 0xd8
%define AC_STATE (H+501*PAGE)
%define AC_NAM (AC_STATE+0x110)
%define AC_NABM (AC_STATE+0x112)
%define AC_POS (AC_STATE+0x114)

section .text
ac97_prepare:
    ; Antes de publicar CR3. Dos paginas supervisor, ninguna escritura DMA.
    mov eax, 0x40000000
    cpuid
    xor ebx, 0x54474354
    xor ecx, 0x43544743
    xor edx, 0x47435447
    or ebx, ecx
    or ebx, edx
    jnz domain_stop
    mov eax, AC_CFG
    call pci_read
    cmp eax, 0x24158086
    jne domain_stop
    mov eax, 0x400
    call ac97_command
    cmp ax, 0x400
    jne domain_stop
    extern ac97_delta, ac97_dte_delta, doom_data_delta
    lea rax, [r14+ac97_delta+PAGE]
    bts rax, 61
    lea rdi, [ac97_pt+8]
    lea rdx, [rax-PAGE+1]
    or ax, 0x203
    mov [ac97_dte+32*AC_RID], rax
    mov dword [ac97_dte+32*AC_RID+8], 2
    mov [rdi], rdx
    add rdi, 8
    lea rax, [r14+doom_data_delta]
    add rax, DOOM_AC97_PCM
    or al, 1
    bts rax, 61
    mov ecx, 22
.map:
    stosq
    add rax, PAGE
    loop .map
    lea rax, [r14+ac97_delta+3]
    bts rax, 63
    mov [paging_pt+501*8], rax
    lea rdi, [ac97_bdl]
    mov eax, 0x2000
    mov ecx, 23
.lot:
    stosd
    mov edx, eax
    mov eax, 1920
    stosd
    lea eax, [rdx+3840]
    loop .lot
    ret

ac97_command:
    push rax
    mov eax, AC_CFG+4
    mov dx, 0xcf8
    out dx, eax
    mov dl, 0xfc
    pop rax
    out dx, ax
    in ax, dx
    ret

section .aux
ac97_gate:
    cmp rdi, 0x1000a
    jne scanline
    cmp byte [closed], 0
    jne refuse
    mov r8, AC_STATE+0x100
    test rdx, rdx
    jnz pair_gate.invalid
    test eax, eax
    jz .poll
    cmp rsi, 1
    jne pair_gate.invalid
    cmp byte [r8+0x14], 0
    jne refuse
    mov eax, 1
    call ac97_command
    cmp ax, 1
    jne domain_stop
    mov eax, AC_CFG+0x10
    call pci_read
    test al, 1
    jz domain_stop
    and eax, -256
    cmp ax, 0x1000
    jb domain_stop
    mov [r8+0x10], ax
    mov eax, AC_CFG+0x14
    call pci_read
    test al, 1
    jz domain_stop
    and eax, -64
    cmp ax, 0x1000
    jb domain_stop
    mov [r8+0x12], ax
    lea edx, [rax+0x2c]
    mov eax, 2
    out dx, eax
    mov dx, [r8+0x10]
    xor eax, eax
    out dx, ax
    add dx, 2
    out dx, ax
    add dx, 0x16
    out dx, ax
    mov dx, [r8+0x12]
    add dx, 0x1b
    mov al, 2
    out dx, al
    sub dx, 11
    mov eax, 0x1000
    out dx, eax
    add dx, 5
    mov al, 22
    out dx, al
    mov eax, 5
    call ac97_command
    cmp ax, 5
    jne domain_stop
    mov dx, [r8+0x12]
    add dx, 0x1b
    mov al, 1
    out dx, al
    inc byte [r8+0x14]
    jmp success
.poll:
    test rsi, rsi
    jnz pair_gate.invalid
    cmp byte [r8+0x14], 1
    jne refuse
    mov dx, [r8+0x12]
    add dx, 0x16
    in ax, dx
    test al, 16
    jnz .error
    and al, 5
    cmp al, 5
    jne would_block
    call ac97_stop
    inc byte [r8+0x14]
    jmp success
.error:
    call ac97_stop
    jmp domain_fault

section .text
ac97_stop:
    mov dx, [abs AC_NABM]
    add dx, 0x1b
    xor eax, eax
    out dx, al
    mov ax, 0x400
    call ac97_command
    cmp ax, 0x400
    jne domain_stop
    ret

section .doom_ac97 nobits alloc noexec write align=4096
global ac97_bdl, ac97_dte
ac97_dte: resb 8192
ac97_bdl: resb 4096
ac97_pt: resb 4096

section .aux
