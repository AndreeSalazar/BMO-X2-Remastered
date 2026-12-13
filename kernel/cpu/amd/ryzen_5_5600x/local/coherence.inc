; BSP cambia la hoja alineada y publica despues los buzones.
; Todos leen una etiqueta distinta por turno antes de trabajar.
; R12D generacion. RAX y flags volatiles, 8 B de retorno.
replace_window:
    lea rsi, [pt+8]
    mov rax, [rsi+r12*8]
    and al, 0xfd
    xchg [pt+20*8], rax
check_window:
    invlpg [abs WINDOW]
    mov eax, [abs OBSERVE]
    cmp eax, r12d
    jne unexpected
    mov [r9+r12*4+424-4], eax
    inc dword [r9+SEEN]
    ret

; Despues del ultimo ACK ya no se acepta trabajo. Ningun marco se recicla.
revoke:
    xor eax, eax
    xchg [pt+20*8], rax
    mov dword [r9+COMMAND], ROUNDS+1
    jmp retire_local
await_revoke:
    mov edi, LIMIT*2
.next:
    cmp byte [status], 0
    jne park
    cmp dword [slots+COMMAND], ROUNDS+1
    je retire_local
    call sleep_once
    dec edi
    jnz .next
    jmp unexpected
retire_local:
    lock bts dword [r9+CLAIM], 0
    jc unexpected
retire_claimed:
    cmp dword [r9+SEEN], ROUNDS
    jne unexpected
    invlpg [abs WINDOW]
    mov r11, OBSERVE
    jmp pf_probe
confirm_retire:
    mov dword [r9+RETIRED], ROUNDS+1
    test r8d, r8d
    jnz park
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
    mov edi, 64
.wait:
    cmp dword [rsi+ACK], FAILED
    je collect.invalid
    cmp dword [rsi+RETIRED], ROUNDS+1
    je .next
    call sleep_once
    dec edi
    jnz .wait
    cmp dword [r9+NMI_SENT], 0
    jne .timeout
    inc dword [r9+NMI_SENT]
    mov eax, THREADS
    sub eax, ecx
    bt dword [r10+0x300], 12
    jc .timeout
    mov [r9+TARGET], eax
    shl eax, 24
    mov [r10+0x310], eax
.send:
    mov dword [r10+0x300], 0x4400
    mov edi, LIMIT
    jmp .wait
.timeout:
    mov al, 'T'
    jmp publish
.next:
    add rsi, PAGE
    loop .wait
    mov dword [abs HPET+0x140], 0
    mov al, 'L'
    jmp publish

; Solo AP con orden de retirada pendiente. IST4 independiente.
; El ganador del bit CLAIM es el unico que puede confirmar #PF.
force_retire:
    push rax
    lea rax, [r9+NMI_TOP-48]
    cmp rsp, rax
    jne unexpected
    pop rax
    test r8d, r8d
    jz unexpected
    cmp [slots+TARGET], r8d
    jne unexpected
    cmp dword [r9+ACK], ROUNDS
    jne unexpected
    cmp dword [slots+COMMAND], ROUNDS+1
    jne unexpected
    lock bts dword [r9+CLAIM], 0
    jc .late
    inc dword [r9+FORCED]
    mov dword [r10+0x320], 0x10030
    mov dword [r10+0x380], 0
    mov byte [r9+ARMED], 0
    mov ax, 16
    mov ss, ax
    mov rsp, [r9+STACK_PTR]
    jmp retire_claimed
.late:
    iretq
