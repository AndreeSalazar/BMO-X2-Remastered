; BSP, IF=0. Los doce ejecutores confirmaron la baja. No hay sesion
; activa durante la limpieza. R8, R9 y R10 fijos. No usa la pila.
reopen:
    cmp dword [slots+EPOCH], 0
    jne unexpected
    lea rbx, [slots+2*PAGE]
    lea rdi, [slots+HISTORY_A]
.worker:
%ifdef AMD_RESIDENT
    ; check_retired valido ambos extremos antes del borrado.
%else
    cmp dword [rbx+PHASE], 3
    jne unexpected
    cmp dword [rbx+GENERATION], MESSAGES
    jne unexpected
    cmp dword [rbx+EVENT], MESSAGES*8
    jne unexpected
%endif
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
%ifdef AMD_RESIDENT
    clear_worker ACK, 4
    clear_worker EVENT, 8
    clear_worker WAIT_END, 8
    clear_worker IPIS, 4
%ifdef AMD_RECOVERY
    clear_worker RETRIES, 4
%endif
    clear_worker SENT, 4
    clear_lease GENERATION, RELOADED
    clear_worker ENTERED, 8
    clear_worker EXITED, 8
    clear_worker WAIT_TICKS, 8
    clear_worker WAIT_START, 8
    clear_worker USER_IP, 8
    clear_worker USER_SP, 8
    clear_worker CR2_LOG, 8
%else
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
%endif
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
%ifdef AMD_RESIDENT
%include "cpu/amd/ryzen_5_5600x/pair/recover.inc"
%endif
