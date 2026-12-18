; BSP despues de doce recargas. Sin llamadas, IF=0. RAX/RBX/RCX/RSI
; volatiles. DL conserva FLUSH. Una sola oportunidad de recuperacion.
; Clase 0 = dos cierres normales. Clase 3 = una baja y un par cancelado.
check_retired:
    xor ecx, ecx
    lea rbx, [slots+2*PAGE]
    lea rsi, [slots+4*PAGE]
.next:
    mov rax, [rbx+TOKEN]
    or rax, [rbx+FINISH]
    or rax, [rbx+ACTIVE]
    jnz unexpected
    ; ARMED pertenece ahora al HLT de la barrera, no al proceso.
    cmp dword [rbx+RELOADED], 1
    jne unexpected
    mov eax, [rbx+EVENT]
    test al, 5
    jnz unexpected
    shr eax, 3
    cmp eax, [rsi+GENERATION]
    jb unexpected
    sub eax, [rsi+GENERATION]
    cmp eax, 1
    ja unexpected
    cmp dword [rbx+GENERATION], MESSAGES
    ja unexpected
    cmp dword [rbx+ACK], 1
    jne .failed
    cmp dword [rbx+TRAP], 0
    jne unexpected
    cmp dword [rbx+PHASE], 4
    je .cancelled
    cmp dword [rbx+PHASE], 3
    jne unexpected
    cmp dword [rbx+GENERATION], MESSAGES
    jne unexpected
    cmp dword [rbx+EVENT], MESSAGES*8
    jne unexpected
    jmp .more
.cancelled:
    test byte [rbx+EVENT], 2
    jz unexpected
    add ecx, 1
    jmp .more
.failed:
    cmp dword [rbx+ACK], FAILED
    jne unexpected
    cmp dword [rbx+TRAP], CANCEL_CODE
%ifndef AMD_RECOVERY
    je .recover
    cmp dword [rbx+TRAP], 14
%endif
    jne flush_all
.recover:
    test byte [rbx+EVENT], 2
    jnz flush_all
    add ecx, 2
.more:
    cmp rbx, rsi
    ja .done
    mov rbx, rsi
    lea rsi, [slots+2*PAGE]
    jmp .next
.done:
    test ecx, ecx
    jz flush_all.wipe
    cmp ecx, 3
    jne flush_all
    jmp flush_all.wipe
