; BSP solamente. RDI = historial A, RSI = puesto A. IF=0. Sin pila.
; El primer proceso cancelo, su par cerro con baja. No sumar trabajo parcial.
    mov eax, [rdi+TRAP-EVENT]
    mov [first_a], eax
    mov edx, [rdi+128+PHASE-EVENT]
    mov [first_b], edx
    cmp eax, CANCEL_CODE
    jne .incomplete
    cmp edx, 4
    jne .incomplete
    cmp dword [rdi+GENERATION-EVENT], 32
    jne .incomplete
    cmp dword [rdi+COST-EVENT], 97
    je .second
.incomplete:
    inc ecx
.second:
    mov r8, 0x37c000080
    lea rbx, [last_a]
.pair:
    mov rdx, [rsi+PROOF]
    mov [rbx], edx
    mov eax, [rsi+COST]
    mov [rbx+8], eax
    mov eax, [rsi+REJECTS]
    mov [rbx+16], eax
    mov eax, [rsi+RETRIES]
    mov [rbx+24], eax
    cmp rdx, r8
    jne .failed
    cmp dword [rsi+COST], 771
    jne .failed
    cmp dword [rsi+REJECTS], 2
    jne .failed
    cmp dword [rsi+GENERATION], MESSAGES
    jne .failed
    cmp dword [rsi+EVENT], MESSAGES*8
    jne .failed
    cmp dword [rsi+PHASE], 3
    je .more
.failed:
    inc ecx
.more:
    add rsi, 2*PAGE
    add rbx, 4
    mov r8, 0x47c000080
    lea rax, [calls_a]
    cmp rbx, rax
    jne .pair
    test ecx, ecx
    jnz .end
