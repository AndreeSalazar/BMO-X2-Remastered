; IF=DF=0 por FMASK. Dos marcos de 128 B a distancias de 512 B.
; RCX/R11 volatiles. RAX y RDX son la unica salida.
pair_gate:
    mov r11, rsp
    lea rsp, [stack_top]
    cmp r11, 0x402600
    jb .reject
    cmp r11, 0x402ff8
    ja .reject
    cmp byte [owner], 1
    je .driver
%ifdef INPUT_UNIFIED
    cmp rcx, 0x400005
    jne .reject
    cmp byte [owner], 3
    je service_reply
    cmp byte [owner], 2
    jne .reject
%else
    cmp byte [owner], 2
    jne .reject
    cmp rcx, 0x400005
    jne .reject
%endif
.manager:
    sub rsp, 512
    jmp .save
.reject:
    jmp domain_fault
.driver:
    cmp rcx, 0x403005
    jne .reject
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
    hot_base
    cmp rax, 1
    ja .unknown
    cmp byte [hot(owner)], 1
    jne .reader
    cmp byte [hot(closed)], 3
    je reset_gate
    cmp byte [hot(closed)], 0
    jne .reject
    test rdi, rdi
    jz refuse
    cmp rdi, [domain_handle]
    je .irq
    cmp rdi, [hot(cancel_grant)]
    je .control
    cmp rdi, [hot(tx)]
    jne refuse
    test rax, rax
    jz .space
    cmp rsi, 1
    jne .invalid
    cmp byte [hot(full)], 0
    jne would_block
    jmp enqueue
.control:
    cmp rsi, 2
    jne .invalid
    test rax, rax
    jnz .cancel
    test rdx, rdx
    jnz .invalid
    cmp byte [hot(waiting)], 1
    jne would_block
    mov rdx, [hot(ticket)]
    jmp return_pair
.cancel:
    test rdx, rdx
    jz .invalid
    cmp byte [hot(waiting)], 1
    jne .obsolete
    cmp rdx, [hot(ticket)]
    jne .obsolete
    cmp byte [hot(full)], 0
    jne would_block
    ; Punto de decision con IF=0. La igualdad ya pertenece al plazo.
    mov rax, [abs HPET+0xf0]
.cancel_compare:
    cmp rax, [hot(due)]
    jae .expired
    mov byte [hot(waiting)], 2
    inc qword [hot(external)]
    jmp to_reader
.expired:
    inc qword [hot(late)]
    mov byte [hot(waiting)], 3
    jmp to_reader
.obsolete:
    inc qword [hot(stale)]
    jmp refuse
.irq:
    or rax, rsi
    or rax, rdx
    jnz .invalid
    cmp byte [hot(full)], 0
    jne would_block
    jmp sleep_input
.space:
    test rdx, rdx
    jnz .invalid
    cmp rsi, 1
    ja .invalid
    jmp wait_space
.reader:
    test rdi, rdi
    jz refuse
    cmp rdi, [hot(rx)]
%ifdef INPUT_UNIFIED
    jne service_gate
%elifdef INPUT_DESK
    jne scanline
%else
    jne refuse
%endif
    or rax, rdx
    jnz .invalid
    cmp rsi, 1
    ja .invalid
    cmp byte [hot(full)], 1
    je consume
    test rsi, rsi
    jz would_block
    inc qword [hot(ticket)]
    jz domain_stop
    mov rax, [abs HPET+0xf0]
    add rax, DEADLINE
    jc domain_stop
    mov [hot(due)], rax
    mov qword [hot(reader_budget)], 0
    mov byte [hot(waiting)], 1
    jmp to_driver
.unknown:
    status -1
    jmp empty_result
.invalid:
    status -3
    jmp empty_result
refuse:
    inc qword [denied]
    status -2
    jmp empty_result
would_block:
    inc qword [blocked]
    status -4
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
