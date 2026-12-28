; ABI de la sonda: WAIT(0) e INVOKE(1). Sin entrada DMA desde usuario.
section .text.wait_enter progbits alloc exec nowrite align=1
ring3_enter:
    push r12
    push r13
    push r14
    push r15
    mov [wait_ksp], rsp
%ifdef REOPEN
    cmp byte [r14+60], 2
    jne .first
    ; Continuar el mismo marco de usuario, sin recrear su pila.
    mov eax, AUDIO_TOKEN+1
    xor edx, edx
    jmp ring3_gate.return
.first:
%endif
    mov edi, AUDIO_TOKEN
    xor esi, esi
%ifdef WAIT_CANCEL
    inc esi
%endif
    push 0x1b
    push USER_STACK+4096-8
    push 2
    push 0x23
    push USER_CODE+16
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
    xor ebp, ebp
    xor r8d, r8d
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
    xor r14d, r14d
    xor r15d, r15d
    iretq

section .text.wait_gate progbits alloc exec nowrite align=1
ring3_gate:
    mov [wait_usp], rsp
    mov [wait_r12], r12
    mov [wait_r13], r13
    mov [wait_r14], r14
    mov [wait_r15], r15
    mov rsp, [wait_ksp]
    mov r15, [rsp]
    mov r14, [rsp+8]
    mov r13, [rsp+16]
    mov r12, [rsp+24]
    ; La unica puerta Rust retorna a USER_CODE+5. Nunca SYSRET.
    test r11d, 0x3000
    jnz fail
    cmp rcx, USER_CODE+5
    jne fail
    cmp qword [wait_usp], USER_STACK
    jb fail
    cmp qword [wait_usp], USER_STACK+4096-8
    ja fail
    test dword [wait_usp], 7
    jnz fail
    mov [wait_rip], rcx
%ifdef AUDIO_HANDOFF
    cmp byte [handoff_phase], 2
    je handoff_peer_gate
    cmp rsi, 5
    je handoff_measure
%endif
%ifdef REOPEN
    movzx r8d, byte [r14+60]
    add r8d, AUDIO_TOKEN-1
    cmp rdi, r8
%else
    cmp rdi, AUDIO_TOKEN
%endif
    jne .old
    test rax, rax
    jz .wait
    cmp rax, 1
    jne fail
    cmp rsi, 3
    je .finish
    cmp rsi, 4
    jne fail
    test rdx, rdx
    jnz fail
    cmp byte [r14+74], 0
    jne fail
    inc byte [r14+73]
    mov byte [r14+37], 3
    call rtc_disable
    lea edx, [r13+0x1b]
    xor eax, eax
    out dx, al
    lea edx, [r13+0x16]
    in ax, dx
    test al, DCH
    jz fail
    mov [r14+16], ax
    mov rax, -6
    mov edx, 3
    jmp .receipt
.wait:
    or rsi, rdx
    jnz fail
    cmp byte [r14+74], 0
    jne fail
    inc byte [r14+72]
    call irq_wait
    mov [r14+16], ax
    movzx edx, byte [r14+37]
    xor eax, eax
    cmp dl, 1
    je .receipt
    mov rax, -4
.receipt:
    mov [wait_result], rdx
    mov [r14+80], rax
    mov byte [r14+74], 1
    jmp .return
.old:
    inc byte [r14+75]
    xor edx, edx
    mov rax, -2
.return:
    push 0x1b
    push qword [wait_usp]
    push 2
    push 0x23
    push qword [wait_rip]
    mov r12, [wait_r12]
    mov r13, [wait_r13]
    mov r14, [wait_r14]
    mov r15, [wait_r15]
    xor r8d, r8d
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
    iretq
.finish:
    cmp byte [r14+74], 1
    jne fail
    cmp rdx, [wait_result]
    jne fail
    mov [r14+76], edx
%ifdef AUDIO_HANDOFF
    cmp byte [r14+60], 2
    jne .continue
    ; El permiso CPU del primer servicio no sobrevive al fin de DMA.
    call handoff_drop
.continue:
%endif
    movzx eax, word [r14+16]
    pop r15
    pop r14
    pop r13
    pop r12
    ret
