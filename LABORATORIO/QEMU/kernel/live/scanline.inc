; Solo owner 2 tras salvar el marco. IF=DF=0. Una linea por INVOKE.
; Handle de salida vinculado a la generacion de RX. Sin punteros de usuario.
scanline:
%ifndef INPUT_APPS
    cmp byte [closed], 0
    jne refuse
    mov rcx, [rx]
    test rcx, rcx
    jz refuse
%endif
    add rcx, 4
    cmp rdi, rcx
    jne refuse
%ifdef INPUT_APPS
    dec rax
    sub rsi, 8
    or rax, rsi
    jnz .bad
    cmp rdx, 600
    jb .copy
.bad:
    jmp pair_gate.invalid
.copy:
%else
    cmp rax, 1
    jne pair_gate.invalid
    cmp rsi, 8
    jne pair_gate.invalid
    cmp rdx, 600
    jae pair_gate.invalid
%endif
    imul edi, edx, 3200
%ifdef INPUT_APPS
    add rdi, H+43*PAGE
%else
    add rdi, H+32*PAGE
%endif
    mov esi, 0x402040
    mov ecx, 400
    rep movsq
    jmp success
