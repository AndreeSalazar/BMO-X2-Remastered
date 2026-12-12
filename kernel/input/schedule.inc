; BSP, IF=0, IST3 con marco externo de 40 B. Guardar los 15 registros
; y los cinco campos IRETQ en una zona privada de la pila BSP por dueno.
; Solo el temporizador copia marcos de IRQ. Nunca se importan desde CPL3.
schedule:
    cld
    cmp qword [rsp+32], 0x1b
    jne .bad
    test qword [rsp+16], ~0x10ad7
    jnz .bad
    cmp qword [rsp+24], 0x402600
    jb .bad
    cmp qword [rsp+24], 0x402ff8
    ja .bad
    push rax
    mov rax, [rsp+8]
    cmp byte [owner], 1
    jne .reader
    sub rax, 0x403000
    cmp rax, DRIVER_BYTES
    jae .bad
    bt dword [driver_bits], eax
    jnc .bad
    inc qword [driver_budget]
    cmp byte [closed], 3
    jne .normal
    cmp qword [driver_budget], 16
    jb .same
    jmp .expired
.normal:
    cmp qword [driver_budget], 512
    jae .expired
    cmp byte [paused], 2
    je .driver
    cmp byte [waiting], 1
    jne .same
    cmp byte [full], 0
    jne .driver
    mov rax, [abs HPET+0xf0]
    cmp rax, [due]
    jb .same
.driver:
    inc qword [preempt_driver]
    mov eax, 1
    jmp .save
.bad:
    mov al, 'V'
    out 0xe9, al
    jmp domain_fault
.reader:
    cmp byte [owner], 2
    jne domain_stop
    sub rax, 0x400000
    cmp rax, READER_BYTES
    jae .bad
    bt dword [reader_bits], eax
    jnc .bad
    inc qword [reader_budget]
    cmp qword [reader_budget], 16
    jae .expired
    cmp byte [paused], 1
    jne check_space_tick
.yield_reader:
    inc qword [preempt_reader]
    mov eax, 2
.save:
    or [paused], al
    push rbx
    push rcx
    push rdx
    push rsi
    push rdi
    push rbp
    push r8
    push r9
    push r10
    push r11
    push r12
    push r13
    push r14
    push r15
    mov rsi, rsp
    lea rdi, [stack_top-160]
    cmp al, 1
    je .copy
    sub rdi, 512
.copy:
    mov ecx, 20
    rep movsq
    cmp al, 1
    je to_reader
    jmp to_driver
.expired:
    inc qword [expired]
    jmp client_loss
.same:
    pop rax
    iretq
restore_slice:
    pop r15
    pop r14
    pop r13
    pop r12
    pop r11
    pop r10
    pop r9
    pop r8
    pop rbp
    pop rdi
    pop rsi
    pop rdx
    pop rcx
    pop rbx
    pop rax
    iretq
