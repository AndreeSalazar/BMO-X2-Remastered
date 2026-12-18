; IF=DF=0. R14 base de imagen. Verificar tipo 7, formato y prestamo
; exacto. La pantalla solo se mapea en CPL0 al recibir el ultimo acuse.
loan:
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
    mov r8, [rax]
    mov rax, [direct_response]
    test rax, rax
    jz .bad
    mov rdx, [rax+8]
    mov rcx, rdx
    shr rcx, 47
    cmp ecx, 0x1ffff
    jne .bad
    sub r8, rdx
    jc .bad
    test r8w, PAGE-1
    jnz .bad
    cmp r8, RAM
    jb .bad
    mov eax, 0xfec00000-FRAME_PAGES*PAGE
    cmp r8, rax
    ja .bad
    mov rax, [memory_response]
    test rax, rax
    jz .bad
    mov rcx, [rax+8]
    lea rdx, [rcx-1]
    cmp rdx, 1023
    ja .bad
    mov rsi, [rax+16]
    test rsi, rsi
    jz .bad
    xor edx, edx
    xor edi, edi
.next:
    lodsq
    test rax, rax
    jz .bad
    cmp [rax], rdx
    jb .bad
    mov rdx, [rax+8]
    test rdx, rdx
    jz .bad
    add rdx, [rax]
    jc .bad
    cmp qword [rax+16], 7
    jne .skip
    cmp [rax], r8
    jne .skip
    cmp qword [rax+8], IMAGE_BYTES
    jb .bad
    inc edi
.skip:
    loop .next
    cmp edi, 1
    jne .bad
    mov [video], r8
    jmp build_map
.bad:
    mov al, 'F'
    jmp stop
