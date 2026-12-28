; Desde IST o puerta, IF=0. Retirar bloque y cuadro antes de exponer. Al terminar retirar todo CPL3.
retire:
    cli
    cld
    mov rsp, KSP
    mov [reason], al
    mov r10, APIC
    mov dword [r10+0x320], 0x10030
    mov dword [r10+0x380], 0
    xor eax, eax
    mov [token], rax
    cmp byte [reason], 'S'
    jne .drop
    cmp dword [serial], TURNS
    jbe .bad
    cmp dword [serial], LIMIT
    jb .attach
    je .drop
.bad:
    mov byte [reason], 'D'
.drop:
    lea rdi, [low_pt]
    mov ecx, 512
    rep stosq
%ifdef ASSET_BYTES
    ; Retirar toda la rama R/NX, incluso ante fallo o cancelacion.
    lea rdi,[low_l2+4*8]
    mov ecx,((ASSET_BYTES+0x1fffff)/0x200000)
    rep stosq
%endif
    mov rax, cr3
    mov cr3, rax
.attach:
    mov rax, [physical]
    add rax, 20*PAGE+3
    bts rax, 63
    frame_list high_pt, 20
.buffers:
    stosq
    add rax, PAGE
    loop .buffers
    cmp byte [reason], 'S'
    jne .erase
    mov rax, [video]
    add rax, 0x1b
    bts rax, 63
    lea rdi, [video_pt]
    mov ecx, FRAME_PAGES
.video:
    stosq
    add rax, PAGE
    loop .video
    mov rax, [physical]
    add rax, 13*PAGE+3
    mov [high_l2+8], rax
    mov rax, cr3
    mov cr3, rax
    ; Solo los bytes visibles. El receptor ya recorto el borde en CPL3.
    lea rsi, [frame]
    mov rdi, VIEW
    mov ecx, PIXELS/2
    rep movsq
    xor eax, eax
    mov [high_l2+8], rax
    lea rdi, [video_pt]
    mov ecx, 512
    rep stosq
    cmp dword [serial], LIMIT
    je .erase
    lea rdi, [high_pt+20*8]
    mov ecx, FRAME_PAGES
    rep stosq
    mov rax, cr3
    mov cr3, rax
    mov al, '.'
    out 0xe9, al
    mov dword [r10+0x320], 48
    mov dword [r10+0x380], 2500000
    sti
    hlt
.resume:
    cli
    jmp fault
.erase:
    mov rax, cr3
    mov cr3, rax
    xor eax, eax
    lea rdi, [user_stack]
    mov ecx, (2+FRAME_PAGES)*512
    rep stosq
    lea rdi, [high_pt+18*8]
    mov ecx, 2+FRAME_PAGES
    rep stosq
    mov rax, cr3
    mov cr3, rax
    mov al, [reason]
stop:
    out 0xe9, al
.idle:
    hlt
    jmp .idle
