; Recrear solo el mezclador B. Doom conserva su CR3, pila y estado.
pair_out_service_state:
    cmp dword [r9+TAG], 2
    jne denied
    cmp rdi, [r9+TOKEN]
    jne denied
    test rdx, rdx
    jnz invalid
    movzx edx, byte [abs POUT_STATUS+32]
    jmp ok

pair_out_recreate:
    cmp qword [r12+16], 480
    jne pair_out_fail
    cmp dword [r9+GENERATION], 1
    jne pair_out_fail
    cmp byte [r9+PHASE], 1
    jne pair_out_fail
    lea rdi, [stack_b]
    xor eax, eax
    mov ecx, PAGE/8
    rep stosq
    fxrstor64 [r9+FX_B]
    mov dword [r9+COST], 0
    mov rax, [abs REF]
    add rax, 250000000
    mov [r9+UNTIL], rax
    mov byte [r12], 3
    mov byte [r12+32], 1
    mov rsp, [r9+STACK_PTR]
    push 0x2b
    push 0x402ff8
    push 0x202
    push 0x33
    push 0x400010
    mov edi, 0x10104
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
    xor ebp, ebp
    xor esi, esi
    xor r8d, r8d
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
    xor r14d, r14d
    xor r15d, r15d
    iretq
