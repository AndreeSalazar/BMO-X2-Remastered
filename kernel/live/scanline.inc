; Solo owner 2 tras salvar el marco. IF=DF=0. Una linea por INVOKE.
; Handle de salida vinculado a la generacion de RX. Sin punteros de usuario.
scanline:
    cmp byte [closed], 0
    jne refuse
    mov rcx, [rx]
    test rcx, rcx
    jz refuse
    add rcx, 4
    cmp rdi, rcx
    jne refuse
    cmp rax, 1
    jne pair_gate.invalid
    cmp rsi, 8
    jne pair_gate.invalid
    cmp rdx, 600
    jae pair_gate.invalid
    imul edi, edx, 3200
    add rdi, H+32*PAGE
    mov esi, 0x402040
    mov ecx, 400
    rep movsq
    jmp success
