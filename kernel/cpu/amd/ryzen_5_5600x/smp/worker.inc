; AP. R8D LAPIC, R9 pagina propia, R12D siguiente generacion. Sin pila.
; El comando es un valor, nunca un puntero. Sin sondeo tras la ultima ronda.
partition:
    mov [r9+STACK_PTR], rsp
    mov dword [r9+ACK], READY
    xor r12d, r12d
.await:
    mov edi, POLLS*4
.poll:
    cmp byte [status], 0
    jne park
    mov eax, [r9+COMMAND]
    mov edx, eax
    shr edx, 16
    cmp edx, r12d
    jne .changed
    pause
    dec edi
    jnz .poll
    jmp .fail
.changed:
    inc r12d
    cmp edx, r12d
    jne .fail
    movzx ebx, al
    movzx ebp, ah
    mov edx, r8d
    test r12b, 1
    jz .all
    cmp ebp, PRIMARY
    jne .fail
    test dl, 1
    jnz .standby
    shr edx, 1
    jmp .rank
.all:
    cmp ebp, ALL_AP
    jne .fail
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
    jmp park
.fail:
    mov dword [r9+ACK], FAILED
    jmp park
