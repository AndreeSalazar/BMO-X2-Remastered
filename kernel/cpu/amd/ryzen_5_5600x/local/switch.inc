; Dos tareas de prueba de confianza. Marcos de 15 GPR y 5 qwords IST.
; Al volver a A se cierra IF antes de abandonar el ensayo.
switch_out:
    lea rdi, [r9+CTX_A]
    lea rbx, [r9+FX]
    cmp byte [r9+TURN], 1
    je .save
    add rdi, 160
    add rbx, 512
.save:
    fxsave64 [rbx]
    mov rsi, rsp
    mov ecx, 20
    rep movsq
    inc byte [r9+TURN]
    cmp byte [r9+TURN], 2
    jne .back
    fxrstor64 [r9+FX_B]
    lea rsp, [r9+CTX_B]
    jmp restore_gpr
.back:
    cmp dword [r9+CTX_B+24], 0x76543210
    jne unexpected
.restore_a:
    fxrstor64 [r9+FX]
    lea rsp, [r9+CTX_A]
    and byte [rsp+137], 0xfd
restore_gpr:
    pop rax
    pop rcx
    pop rdx
    pop rbx
    pop rbp
    pop rsi
    pop rdi
%assign n 8
%rep 8
    pop r%+n
%assign n n+1
%endrep
    iretq

task_start:
    lea rdi, [r9+CTX_B]
    mov [rdi+56], r8
    mov [rdi+64], r9
    mov [rdi+72], r10
    lea rax, [task_b]
    mov [rdi+120], rax
    mov word [rdi+128], 8
    mov word [rdi+136], 2
    lea rax, [rsp-B_GAP]
    mov [rdi+144], rax
    mov word [rdi+152], 16
    mov byte [r9+TURN], 1
    call arm_timer
    mov ebx, 0x12345678
    mov ecx, 0x4000000
    sti
task_a:
    inc edx
    cmp byte [r9+TURN], 3
    loopne task_a
task_a_end:
    cli
    cmp byte [r9+TURN], 3
    jne unexpected
    cmp ebx, 0x12345678
    jne unexpected
    movd eax, xmm0
    cmp eax, r8d
    jne unexpected
    call sleep_once
    test r8d, r8d
    jz master_ready
    jmp partition
task_b:
    movd eax, xmm0
    cmp eax, -1
    jne unexpected
    mov ebx, 0x76543210
    mov ecx, 0x4000000
    call arm_timer
    sti
.work:
    inc edx
    loop .work
task_b_end:
    jmp unexpected
