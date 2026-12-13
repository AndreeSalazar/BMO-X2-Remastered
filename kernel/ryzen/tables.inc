; La BSS es privada del ELF. Solo calcular bases fisicas, nunca publicarlas.
; RBP PA del ELF, R11 paginas. La suma exacta precede a toda escritura DTE.
prepare_tables:
    mov al, 'M'
    cmp byte [r11], 2
    jb stop
    lea rsi, [rbp+2*PAGE]
    lea rdi, [bases]
    xor ecx, ecx
    xor ebx, ebx
.base:
    mov [rdi+rcx*8], rsi
    movzx edx, byte [r11+rcx]
    add ebx, edx
    shl edx, 12
    add rsi, rdx
    inc ecx
    cmp ecx, 8
    jb .base
    cmp ebx, PAGES
    jne stop
    ; V=1, IR=IW=0, sin traduccion concedida. Borrar incluso los reservados.
    lea rdi, [tables]
    mov ecx, PAGES*PAGE/8
    xor eax, eax
    rep stosq
    lea rdi, [tables]
    mov ecx, PAGES*PAGE/32
.deny:
    mov byte [rdi], 1
    add rdi, 32
    loop .deny
    mov al, 'D'
    jmp stop
