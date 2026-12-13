; PT unica. El alias supervisor H[11] solo admite escrituras desde CPL0.
; IF=0. Guardar seis hojas exactas del servicio y desconectarlas antes de IRETQ.
to_reader:
    fxsave64 [driver_fx]
    lea rsi, [client_pt+24]
    lea rdi, [saved_pt]
    mov ecx, 6
    rep movsq
map_reader:
    lea rdi, [client_pt+24]
    xor eax, eax
    mov ecx, 6
    rep stosq
    mov rax, cr3
    lea rdx, [rax+(14+DTE_EXTRA)*PAGE+5]
    mov [client_pt], rdx
    add rdx, PAGE+2
    bts rdx, 63
    mov [client_pt+16], rdx
    mov cr3, rax
    mov byte [owner], 2
    inc qword [turns]
    fxrstor64 [reader_fx]
    lea rsp, [stack_top-512-160]
    btr dword [paused], 1
    jc restore_slice
    cmp byte [waiting], 0
    jne resume_wait
    cmp qword [ticket], 0
    jne domain_stop
    jmp first_reader
reader_entry:
    fxrstor64 [reader_fx]
first_reader:
    lea rsp, [stack_top-512]
    push 0x1b
    push 0x402ff8
    push 0x202
    push 0x23
    push 0x400010
    jmp zero_regs
resume_wait:
    xor eax, eax
    xchg al, [waiting]
    lea rsp, [stack_top-512-128]
    cmp qword [rsp+88], 0x400005
    jne domain_stop
    cmp byte [closed], 0
    jne cancel_rx
    cmp al, 3
    jne .check_cancel
    mov byte [late_reply], 1
    jmp late_rx
.check_cancel:
    cmp al, 2
    jne .time
    mov rax, -6
    jmp empty_result
.time:
    mov rax, [abs HPET+0xf0]
    cmp rax, [due]
    jae late_rx
    cmp byte [full], 1
    jne domain_stop
    inc qword [wait_words]
consume:
    jmp resolve_space
take_word:
    xor edx, edx
    xchg rdx, [mail]
    mov byte [full], 0
    inc qword [received]
    xor eax, eax
    jmp return_pair
cancel_rx:
    inc qword [cancelled]
    jmp refuse
late_rx:
    inc qword [timeouts]
    mov rax, -5
    jmp empty_result

to_driver:
    fxsave64 [reader_fx]
    mov rax, cr3
    mov qword [client_pt], 0
    lea rdx, [rax+8*PAGE+7]
    bts rdx, 63
    mov [client_pt+16], rdx
    mov byte [owner], 1
    cmp byte [closed], 0
    jne restart
    lea rsi, [saved_pt]
    lea rdi, [client_pt+24]
    mov ecx, 6
    rep movsq
    mov cr3, rax
    fxrstor64 [driver_fx]
    lea rsp, [stack_top-160]
    btr dword [paused], 0
    jc restore_slice
    lea rsp, [stack_top-128]
    cmp qword [rsp+88], 0x403005
    jne domain_stop
    cmp byte [space_reply], 0
    jne space_timeout
    cmp byte [full], 0
    jne domain_stop
    cmp byte [late_reply], 0
    je success
    mov byte [late_reply], 0
    mov rax, -5
    jmp empty_result
