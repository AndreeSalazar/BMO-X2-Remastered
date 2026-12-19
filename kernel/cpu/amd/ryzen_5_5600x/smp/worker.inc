; AP. R8D LAPIC, R9 pagina propia, R12D siguiente generacion. Solo AMD_LOCAL usa CALL.
; El comando es un valor, nunca un puntero. AMD_LOCAL exige retirada tras la ultima ronda.
partition:
    mov [r9+STACK_PTR], rsp
    mov dword [r9+ACK], READY
    xor r12d, r12d
%ifdef AMD_REST
    xor r13d, r13d
%endif
.await:
%ifdef AMD_LOCAL
    mov edi, LIMIT*2
%else
    mov edi, POLLS*4
%endif
.poll:
    cmp byte [status], 0
    jne park
    mov eax, [r9+COMMAND]
    mov edx, eax
    shr edx, 16
    cmp edx, r12d
    jne .changed
%ifdef AMD_LOCAL
    call sleep_once
%elifdef AMD_REST
    jmp .rest_wait
.rest_charge:
%else
    pause
%endif
    dec edi
    jnz .poll
    jmp .fail
.changed:
%ifdef AMD_REST
    xor r13d, r13d
%endif
    inc r12d
    cmp edx, r12d
    jne .fail
%ifdef AMD_LOCAL
    mov ebx, eax
    call check_window
    mov eax, ebx
%endif
    movzx ebx, al
    movzx ebp, ah
    mov edx, r8d
%ifdef AMD_LOCAL
    test r12b, 1
    jz .all
%ifdef AMD_IDLE
    cmp ebp, IDLE_WIDTH
    jne .fail
    cmp edx, 1
    je .standby
    dec edx
%else
    cmp ebp, PRIMARY
    jne .fail
    test dl, 1
    jnz .standby
    shr edx, 1
%endif
    jmp .rank
.all:
    cmp ebp, ALL_AP
    jne .fail
%else
    master_width ecx, .width_ten
    cmp ecx, ebp
    jne .fail
    cmp ebp, ALL_AP
    je .rank
    cmp ebp, SMT_AP
    je .smt_without_master
    test dl, 1
    jnz .standby
    shr edx, 1
    jmp .rank
.smt_without_master:
    cmp edx, 1
    je .standby
    dec edx
%endif
.rank:
    dec edx
    cmp ebx, edx
    jne .fail
    xor edx, edx
    xor esi, esi
.job:
    mov eax, ebx
    shl eax, 8
    mov ecx, WORDS
.sum:
    add edx, eax
    inc eax
    loop .sum
    inc esi
    add ebx, ebp
    cmp ebx, JOBS
    jb .job
    jmp .done
.standby:
    cmp bl, 0xff
    jne .fail
%ifdef AMD_REST
    mov r13d, 1
%endif
%ifdef AMD_IDLE
    ; Antes del acuse de reserva, exigir que el reloj despierte este HLT.
    ; Solo toca la mascara privada; no cambia la ruta de irq ni de retiro.
    mov ebp, [r9+TICKS]
    add ebp, [r9+RESCUE]
.idle_sleep:
    call sleep_once
    mov eax, [r9+TICKS]
    add eax, [r9+RESCUE]
    cmp eax, ebp
    je .fail
    mov edx, [r9+IDLE_MASK]
    bts edx, r12d
    mov [r9+IDLE_MASK], edx
%endif
    xor edx, edx
    xor esi, esi
.done:
    mov [r9+SUM], edx
    mov [r9+COUNT], esi
    mov [r9+r12*8+HISTORY-8], edx
    mov [r9+r12*8+HISTORY-4], esi
.ack:
    mov [r9+ACK], r12d
    cmp r12d, ROUNDS
    jb .await
%ifdef AMD_LOCAL
    jmp await_revoke
%else
    jmp park
%endif
.fail:
    mov dword [r9+ACK], FAILED
    jmp park
%ifdef AMD_REST
%include "cpu/amd/ryzen_5_5600x/diagnostics/timing_wait.inc"
%endif
