; PT unica. El alias supervisor H[11] solo admite escrituras desde CPL0.
; IF=0. Guardar seis hojas exactas del servicio y desconectarlas antes de IRETQ.
to_reader:
    fxsave64 [driver_fx]
    lea rsi, [client_pt+24]
    lea rdi, [saved_pt]
    mov ecx, 6
    rep movsq
map_reader:
    mov qword [budget], 0
    lea rdi, [client_pt+24]
    xor eax, eax
    mov ecx, 6
    rep stosq
    mov rax, cr3
    lea rdx, [rax+14*PAGE+5]
    mov [client_pt], rdx
    add rdx, PAGE+2
    bts rdx, 63
    mov [client_pt+16], rdx
    mov cr3, rax
    mov byte [owner], 2
    inc qword [turns]
    fxrstor64 [reader_fx]
    cmp byte [waiting], 1
    je .resume
    cmp byte [closed], 0
    jne domain_stop
    lea rsp, [stack_top-512]
    push 0x1b
    push 0x402ff8
    push 0x202
    push 0x23
    push 0x400010
    jmp zero_regs
.resume:
    mov byte [waiting], 0
    lea rsp, [stack_top-512-128]
    cmp qword [rsp+88], 0x400005
    jne domain_stop
    cmp byte [closed], 0
    jne cancel_rx
    mov rax, [ticks]
    cmp rax, [due]
    jae late_rx
    cmp byte [full], 1
    jne domain_stop
consume:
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
    mov qword [budget], 0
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
    lea rsp, [stack_top-128]
    cmp qword [rsp+88], 0x403005
    jne domain_stop
    cmp byte [full], 0
    jne domain_stop
    jmp success
