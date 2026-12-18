; Una LSTAR por CPU autorizada. IF=DF=0 por FMASK. Pila de hasta 40 B.
; R11 conserva el RSP no fiable. R9 supervisor tras salvar el del cliente.
gate_a:
    mov r11, rsp
    mov rsp, STACK_ALIAS+5*PAGE
    push r9
    lea r9, [slots+2*PAGE]
    jmp gate_check
gate_b:
    mov r11, rsp
    mov rsp, STACK_ALIAS+9*PAGE
    push r9
    lea r9, [slots+4*PAGE]
gate_check:
    cmp byte [r9+ACTIVE], 1
    jne unexpected
    cmp rcx, 0x400005
    jne bad_frame
    cmp r11, CALL_SP
    jne bad_frame
    check_session rcx, ecx
    inc dword [r9+COST]
%ifdef AMD_RESIDENT
    cmp dword [r9+COST], CALL_LIMIT
%else
    cmp dword [r9+COST], 256
%endif
    ja expired
    jmp channel
reply:
    pop r9
    push 0x2b
    push CALL_SP
    push 0x202
    push 0x33
    push 0x400005
    xor ecx, ecx
    xor r11d, r11d
    iretq
expired:
    mov eax, 1
    jmp retire_bad
bad_frame:
    mov eax, 2
retire_bad:
    mov [r9+TRAP], eax
    ; Desde IST o puerta. Abandonar el marco antes de usar la pila local.
    mov rsp, [r9+STACK_PTR]
    lock btr dword [r9+EVENT], 2
    lea r11, [slots+2*PAGE]
    cmp dword [r9+TAG], 4
    je .cancel
    lea r11, [slots+4*PAGE]
.cancel:
    lock bts dword [r11+EVENT], 1
    call notify_peer
    mov edx, FAILED
    jmp retire
completed:
    mov edx, 1
retire:
    ; Sin nueva entrada. Cortar autoridad, PTE y FX antes del acuse.
    xor eax, eax
    mov [r9+TOKEN], rax
    mov [r9+FINISH], rax
    cld
    mov [r9+ACCESS], eax
    mov [r9+ACTIVE], al
    mov [r9+ARMED], al
    mov r10, APIC
    mov dword [r10+0x320], 0x10030
    mov [r10+0x380], eax
    mov r8d, [r9+TAG]
    lea rdi, [low_a+2*PAGE]
    cmp r8d, 2
    je .clear
    lea rdi, [low_b+2*PAGE]
.clear:
    mov [rdi], rax
    mov [rdi+16], rax
%ifdef AMD_SURFACE
    mov [r9+SURFACE_KEY], eax
    mov [rdi+32], rax
%endif
    mov rcx, cr3
    mov cr3, rcx
    fxrstor64 [r9+FX_B]
    lea rdi, [r9+FX]
    mov ecx, 64
    rep stosq
    ; Sin CALL desde la retirada. Borrar marcos IST y pila de entrada.
    lea rdi, [r9+FX_B+512]
    mov ecx, (TOP-FX_B-512)/8
    rep stosq
    mov ax, 16
    mov ss, ax
    mov rsp, [r9+STACK_PTR]
%ifdef AMD_BOARD
    mov eax, [abs REF]
%else
    mov rax, [abs REF]
%endif
    mov [r9+EXITED], rax
    mov [r9+ACK], edx
    cmp dword [slots+EPOCH], 0
    je joined
    jmp final_ack

%include "cpu/amd/ryzen_5_5600x/pair/wake.inc"
