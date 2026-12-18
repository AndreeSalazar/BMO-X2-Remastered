; BSP, IF=0. Los doce ejecutores confirmaron la baja. No hay sesion
; activa durante la limpieza. R8, R9 y R10 fijos. No usa la pila.
reopen:
    cmp dword [slots+EPOCH], 0
    jne unexpected
    lea rbx, [slots+2*PAGE]
    lea rdi, [slots+HISTORY_A]
.worker:
    cmp dword [rbx+PHASE], 3
    jne unexpected
    cmp dword [rbx+GENERATION], MESSAGES
    jne unexpected
    cmp dword [rbx+EVENT], MESSAGES*8
    jne unexpected
    mov rax, [rbx+TOKEN]
    or rax, [rbx+FINISH]
    or rax, [rbx+ACTIVE]
    jnz unexpected
    ; Registro privado del BSP. Solo contabilidad y prueba de Rust.
    lea rsi, [rbx+EVENT]
    mov ecx, (LAUNCH-EVENT)/8
    rep movsq
    mov rax, [rbx+WAIT_START]
    stosq
    mov rax, [rbx+WAIT_TICKS]
    stosq
    mov rdx, rdi
    xor eax, eax
    mov [rbx+ACK], eax
    mov [rbx+EVENT], rax
    mov [rbx+WAIT_END], rax
    mov [rbx+IPIS], eax
%ifdef AMD_BOARD
    mov [rbx+RETRIES], eax
%endif
    mov [rbx+SENT], eax
    lea rdi, [rbx+GENERATION]
    mov ecx, (RELOADED-GENERATION)/4
    rep stosd
    mov [rbx+ENTERED], rax
    mov [rbx+EXITED], rax
    mov [rbx+WAIT_TICKS], rax
    mov [rbx+WAIT_START], rax
    mov [rbx+USER_IP], rax
    mov [rbx+USER_SP], rax
    mov rdi, rdx
    add rbx, 2*PAGE
    lea rcx, [slots+4*PAGE]
    cmp rbx, rcx
    je .worker
.ready:
    jmp remap_pair
release_second:
    mov dword [slots+EPOCH], SECOND
    mov byte [slots+LAUNCH], 3
%ifdef AMD_BOARD
    mov byte [stage], 8
%endif
    jmp await_pair
