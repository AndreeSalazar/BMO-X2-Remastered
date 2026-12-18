; Desde IST o puerta, IF=0. Cortar todo CPL3 antes de publicar o borrar.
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
    lea rdi, [low_pt]
    mov ecx, 512
    rep stosq
    mov rax, cr3
    mov cr3, rax
    mov rax, [physical]
    add rax, 19*PAGE+3
    bts rax, 63
    frame_list high_pt, 19
.buffers:
    stosq
    add rax, PAGE
    loop .buffers
    cmp byte [reason], 'S'
    jne .erase
    cmp dword [serial], TURNS
    jne .deny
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
    mov ecx, PIXELS
    rep movsd
    xor eax, eax
    mov [high_l2+8], rax
    lea rdi, [video_pt]
    mov ecx, 512
    rep stosq
    jmp .erase
.deny:
    mov byte [reason], 'D'
.erase:
    mov rax, cr3
    mov cr3, rax
    xor eax, eax
    lea rdi, [user_stack]
    mov ecx, (2+FRAME_PAGES)*512
    rep stosq
    lea rdi, [high_pt+17*8]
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
