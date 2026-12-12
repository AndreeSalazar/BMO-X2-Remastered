; IF=DF=0 por FMASK. Dos marcos de 128 B a distancias de 512 B.
; RCX/R11 volatiles. RAX y RDX son la unica salida.
pair_gate:
    mov r11, rsp
    lea rsp, [stack_top]
    cmp r11, 0x402600
    jb domain_fault
    cmp r11, 0x402ff8
    ja domain_fault
    cmp byte [owner], 1
    je .driver
    cmp byte [owner], 2
    jne domain_fault
    cmp rcx, 0x400005
    jne domain_fault
    sub rsp, 512
    jmp .save
.driver:
    cmp rcx, 0x403005
    jne domain_fault
.save:
    push 0x1b
    push r11
    push 0x202
    push 0x23
    push rcx
    push rbx
    push rbp
    push rdi
    push rsi
    push r8
    push r9
    push r10
    push r12
    push r13
    push r14
    push r15
    cmp rax, 1
    ja .unknown
    cmp byte [owner], 1
    jne .reader
    cmp byte [closed], 3
    je reset_gate
    cmp byte [closed], 0
    jne domain_fault
    test rdi, rdi
    jz refuse
    cmp rdi, [domain_handle]
    je .irq
    cmp rdi, [cancel_grant]
    je .control
    cmp rdi, [tx]
    jne refuse
    test rax, rax
    jz .space
    cmp rsi, 1
    jne .invalid
    cmp byte [full], 0
    jne would_block
    mov [mail], rdx
    mov byte [full], 1
    inc qword [sent]
    jmp success
.control:
    cmp rsi, 2
    jne .invalid
    test rax, rax
    jnz .cancel
    test rdx, rdx
    jnz .invalid
    cmp byte [waiting], 1
    jne would_block
    mov rdx, [ticket]
    jmp return_pair
.cancel:
    test rdx, rdx
    jz .invalid
    cmp byte [waiting], 1
    jne .obsolete
    cmp rdx, [ticket]
    jne .obsolete
    cmp byte [full], 0
    jne would_block
    ; Punto de decision con IF=0. La igualdad ya pertenece al plazo.
    mov rax, [abs HPET+0xf0]
.cancel_compare:
    cmp rax, [due]
    jae .expired
    mov byte [waiting], 2
    inc qword [external]
    jmp to_reader
.expired:
    inc qword [late]
    mov byte [waiting], 3
    jmp to_reader
.obsolete:
    inc qword [stale]
    jmp refuse
.irq:
    or rax, rsi
    or rax, rdx
    jnz .invalid
    cmp byte [full], 0
    jne would_block
    jmp sleep_input
.space:
    test rdx, rdx
    jnz .invalid
    cmp rsi, 1
    ja .invalid
    test rsi, rsi
    jz .space_now
    cmp byte [paused], 2
    je to_reader
.space_now:
    cmp byte [full], 0
    je success
    test rsi, rsi
    jz would_block
    jmp to_reader
.reader:
    test rdi, rdi
    jz refuse
    cmp rdi, [rx]
    jne refuse
    or rax, rdx
    jnz .invalid
    cmp rsi, 1
    ja .invalid
    cmp byte [full], 1
    je consume
    test rsi, rsi
    jz would_block
    inc qword [ticket]
    jz domain_stop
    mov rax, [abs HPET+0xf0]
    add rax, DEADLINE
    jc domain_stop
    mov [due], rax
    mov qword [reader_budget], 0
    mov byte [waiting], 1
    jmp to_driver
.unknown:
    mov rax, -1
    jmp empty_result
.invalid:
    mov rax, -3
    jmp empty_result
refuse:
    inc qword [denied]
    mov rax, -2
    jmp empty_result
would_block:
    inc qword [blocked]
    mov rax, -4
    jmp empty_result
success:
    xor eax, eax
empty_result:
    xor edx, edx
return_pair:
    pop r15
    pop r14
    pop r13
    pop r12
    pop r10
    pop r9
    pop r8
    pop rsi
    pop rdi
    pop rbp
    pop rbx
    xor ecx, ecx
    xor r11d, r11d
    iretq
