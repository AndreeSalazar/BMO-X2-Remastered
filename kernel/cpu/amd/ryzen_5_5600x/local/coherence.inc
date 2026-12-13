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
    mov edi, LIMIT
.wait:
    cmp dword [rsi+ACK], FAILED
    je collect.invalid
    cmp dword [rsi+RETIRED], ROUNDS+1
    je .next
    call sleep_once
    dec edi
    jnz .wait
    mov al, 'T'
    jmp publish
.next:
    add rsi, PAGE
    loop .wait
    mov al, 'L'
    jmp publish
