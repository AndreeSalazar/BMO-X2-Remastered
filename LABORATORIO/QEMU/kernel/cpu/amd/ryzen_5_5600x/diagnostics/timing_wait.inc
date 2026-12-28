; Solo despues de recibir una orden de reserva. COMMAND tiene su linea propia.
; Contadores fuera de esa linea. IF=0: el plazo evita esperar a un IPI.
.rest_wait:
    test r13d, r13d
    jz .rest_pause
    cmp dword [r9+REST_MODE], 1
    je .rest_native
%ifdef AMD_REST_MODEL
    cmp dword [r9+REST_MODE], 2
    jne .rest_fallback
    cmp r12d, 1
    jne .rest_fallback
    cmp dword [r9+REST_EMPTY], 0
    je .rest_recheck
    ; Segunda entrada modelada: el BSP publicara justo despues del armado.
    mov dword [r9+REST_ARMED], 1
.rest_model_spin:
    cmp byte [status], 0
    jne park
    mov eax, [r9+COMMAND]
    shr eax, 16
    cmp eax, r12d
    jne .rest_recheck
    pause
    dec edi
    jnz .rest_model_spin
    jmp .fail
%endif
.rest_fallback:
    cmp r13d, 1
    jne .rest_pause
    inc dword [r9+REST_FALLBACK]
    mov r13d, 2
.rest_pause:
    pause
    jmp .rest_charge
.rest_native:
    lea rax, [r9+COMMAND]
    xor ecx, ecx
    xor edx, edx
    monitorx
.rest_recheck:
    cmp byte [status], 0
    jne park
    mov eax, [r9+COMMAND]
    mov edx, eax
    shr edx, 16
    cmp edx, r12d
    jne .rest_race
%ifdef AMD_REST_MODEL
    cmp dword [r9+REST_MODE], 2
    je .rest_return
%endif
    inc dword [r9+REST_ENTERED]
    xor eax, eax
    mov ebx, REST_CLOCKS
    mov ecx, 2
    mwaitx
.rest_return:
    mov eax, [r9+COMMAND]
    mov edx, eax
    shr edx, 16
    cmp edx, r12d
    jne .changed
    inc dword [r9+REST_EMPTY]
    jmp .rest_charge
.rest_race:
    inc dword [r9+REST_RACES]
    jmp .changed
