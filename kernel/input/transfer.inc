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
%ifdef INPUT_APPS
    lea rcx, [rdx+3*PAGE]
    mov [client_pt+8], rcx
%endif
    add rdx, PAGE+2
    bts rdx, 63
    mov [client_pt+16], rdx
%ifdef INPUT_APPS
    mov rdx, [service_view]
    mov [client_pt+32], rdx
%elifdef INPUT_UNIFIED
    mov rdx, [service_slots+8]
    mov [client_pt+32], rdx
    mov rdx, [service_slots+24]
    mov [client_pt+40], rdx
%endif
    mov cr3, rax
%ifdef INPUT_UNIFIED
    cmp byte [hot(owner)], 3
    mov byte [hot(owner)], 2
    fxrstor64 [reader_fx]
    je service_done
    inc qword [hot(turns)]
%else
    mov byte [hot(owner)], 2
    inc qword [hot(turns)]
    fxrstor64 [reader_fx]
%endif
    lea rsp, [stack_top-512-160]
    btr dword [hot(paused)], 1
    jc restore_slice
    cmp byte [hot(waiting)], 0
    jne resume_wait
    cmp qword [hot(ticket)], 0
    jne domain_stop
    jmp first_reader
reader_entry:
    fxrstor64 [reader_fx]
first_reader:
    lea rsp, [stack_top-512]
%ifdef INPUT_UNIFIED
    xor edi, edi
    xor esi, esi
worker_frame:
%endif
    push 0x1b
    push 0x402ff8
    push 0x202
    push 0x23
    push 0x400010
%ifdef INPUT_UNIFIED
    jmp worker_regs
%else
    jmp zero_regs
%endif
resume_wait:
    xor eax, eax
    xchg al, [hot(waiting)]
    lea rsp, [stack_top-512-128]
    cmp qword [rsp+88], 0x400005
    jne domain_stop
    cmp byte [hot(closed)], 0
    jne cancel_rx
    cmp al, 3
    jne .check_cancel
    mov byte [hot(late_reply)], 1
    jmp late_rx
.check_cancel:
    cmp al, 2
    jne .time
    status -6
    jmp empty_result
.time:
    mov rax, [abs HPET+0xf0]
    cmp rax, [hot(due)]
    jae late_rx
    cmp byte [hot(full)], 1
    jne domain_stop
    inc qword [hot(wait_words)]
consume:
    jmp resolve_space
take_word:
    xor edx, edx
    xchg rdx, [hot(mail)]
    mov byte [hot(full)], 0
    inc qword [hot(received)]
    xor eax, eax
    jmp return_pair
cancel_rx:
    inc qword [hot(cancelled)]
    jmp refuse
late_rx:
    inc qword [hot(timeouts)]
    status -5
    jmp empty_result

to_driver:
    fxsave64 [reader_fx]
    mov rax, cr3
%ifdef INPUT_APPS
    xor edx, edx
    mov [client_pt], rdx
    mov [client_pt+8], rdx
%else
    mov qword [client_pt], 0
%endif
    lea rdx, [rax+8*PAGE+7]
    bts rdx, 63
    mov [client_pt+16], rdx
    mov byte [hot(owner)], 1
    cmp byte [hot(closed)], 0
    jne restart
    lea rsi, [saved_pt]
    lea rdi, [client_pt+24]
    mov ecx, 6
    rep movsq
    mov cr3, rax
    fxrstor64 [driver_fx]
    lea rsp, [stack_top-160]
    btr dword [hot(paused)], 0
    jc restore_slice
    lea rsp, [stack_top-128]
    cmp qword [rsp+88], 0x403005
    jne domain_stop
    cmp byte [space_reply], 0
    jne space_timeout
    cmp byte [hot(full)], 0
    jne domain_stop
    cmp byte [hot(late_reply)], 0
    je success
    mov byte [hot(late_reply)], 0
    status -5
    jmp empty_result
