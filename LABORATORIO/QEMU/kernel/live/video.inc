; Q35 directo. IF=DF=0. Mapa Limine ordenado y sin solapes ya validado
; por inventory. R9 cuenta, R10 vector, R11 HHDM. Preservar R13 y R14.
video_map:
    mov rax, [framebuffer_response]
    test rax, rax
    jz .bad
    cmp qword [rax+8], 1
    jne .bad
    mov rax, [rax+16]
    test rax, rax
    jz .bad
    mov rax, [rax]
    test rax, rax
    jz .bad
    cmp qword [rax+LimineFramebuffer.width], 800
    jne .bad
    cmp qword [rax+LimineFramebuffer.height], 600
    jne .bad
    cmp qword [rax+LimineFramebuffer.pitch], 3200
    jne .bad
    cmp word [rax+LimineFramebuffer.bpp], 32
    jne .bad
    cmp dword [rax+LimineFramebuffer.memory_model], 0x08100801
    jne .bad
    cmp word [rax+LimineFramebuffer.green_shift], 0x0808
    jne .bad
    cmp byte [rax+LimineFramebuffer.blue_shift], 0
    jne .bad
    mov rax, [rax]
    sub rax, r11
    jc .bad
    test ax, PAGE-1
    jnz .bad
    cmp rax, 128*1024*1024
    jb .bad
    mov edx, 0xfec00000-469*PAGE
    cmp rax, rdx
    jbe .search
.bad:
    mov al, 'B'
    out 0xe9, al
    jmp domain_stop
.search:
    mov rcx, r9
.next:
    mov rdx, [r10+rcx*8-8]
    cmp [rdx], rax
    je .found
    loop .next
    jmp .bad
.found:
    cmp qword [rdx+16], 7
    jne .bad
    cmp qword [rdx+8], 1920000
    jb .bad
    ; Solo supervisor UC, RW NX. 469 hojas 32..500, nunca en la PT de E/S.
    bts rax, 63
    or al, 0x1b
%ifdef INPUT_APPS
    lea rdi, [paging_pt+43*8]
%else
    lea rdi, [paging_pt+32*8]
%endif
    mov ecx, 469
.fill:
    stosq
    add rax, PAGE
    loop .fill
%ifndef INPUT_APPS
    ; El FX del lector vive en la misma reserva BSP que en unified.
    lea rsi, [driver_fx]
    lea rdi, [reader_fx]
    mov cl, 64
    rep movsq
%endif
    jmp publish_domain
