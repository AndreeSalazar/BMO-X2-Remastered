; Estado supervisor. Cada CPU escribe su alta y su acuse una vez.
; IF=0, R8D LAPIC y R9/R10 fijos. sleep_once conserva salvo RAX.
rendezvous:
    mov byte [r9+LAUNCH], 1
    test r8d, r8d
    jz master
    mov edi, 2048
.start:
    cmp byte [slots+LAUNCH], 2
    je .ready
    call sleep_once
    dec edi
    jnz .start
    jmp unexpected
.ready:
    cmp r8d, 2
    je start_service
    cmp r8d, 4
    je start_service
    mov edi, 2048
.wait:
    cmp byte [slots+FLUSH], 1
    je .flush
    call sleep_once
    dec edi
    jnz .wait
    jmp unexpected
.flush:
    call reload_space
    mov byte [r9+RELOADED], 1
    jmp park
master:
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
    mov edi, LIMIT
.ready:
    cmp byte [rsi+LAUNCH], 1
    je .next
    call sleep_once
    dec edi
    jnz .ready
    jmp timeout
.next:
    add rsi, PAGE
    loop .ready
    mov al, 'P'
    out 0xe9, al
    mov byte [slots+LAUNCH], 2
    mov edi, 1024
.done:
    cmp dword [slots+2*PAGE+ACK], 0
    je .later
    cmp dword [slots+4*PAGE+ACK], 0
    jne flush_all
.later:
    call sleep_once
    dec edi
    jnz .done
timeout:
    mov al, 'T'
    jmp publish
flush_all:
    mov byte [slots+FLUSH], 1
    call reload_space
    mov byte [r9+RELOADED], 1
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
    mov edi, LIMIT
.wait:
    cmp byte [rsi+RELOADED], 1
    je .next
    call sleep_once
    dec edi
    jnz .wait
    jmp timeout
.next:
    add rsi, PAGE
    loop .wait
    mov dword [abs HPET+0x140], 0
    xor eax, eax
    lea rdi, [stack_a]
    mov ecx, 2*PAGE/8
    rep stosq
    lea rdi, [slots+2*PAGE+MAIL]
    mov ecx, 4
    rep stosq
    lea rdi, [slots+4*PAGE+MAIL]
    mov ecx, 4
    rep stosq
    mov al, 'D'
    cmp dword [slots+2*PAGE+ACK], 1
    jne .finish
    cmp dword [slots+4*PAGE+ACK], 1
    jne .finish
    mov al, 'R'
.finish:
    jmp publish
