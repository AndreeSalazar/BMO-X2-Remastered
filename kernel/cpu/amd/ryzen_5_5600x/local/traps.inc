; IF=0. Las tres pruebas conservan R8/R9/R10. IST1 normal, IST2 doble.
local_tests:
    mov r10, APIC
    movd xmm0, r8d
    fxsave64 [r9+FX]
    pcmpeqd xmm0, xmm0
    ; Imagen inicial B en BSS limpia, MXCSR y FCW por defecto.
    mov word [r9+FX_B], 0x37f
    mov dword [r9+FX_B+24], 0x1f80
    mov dword [r9+FX_B+160], -1
.restore:
    fxrstor64 [r9+FX]
    movd eax, xmm0
    cmp eax, r8d
    jne unexpected
ud_probe:
    ud2
ud_resume:
    mov ax, 0x38
gp_probe:
    mov ds, ax
gp_resume:
    lea r11, [rsp-PAGE-8]
    jmp pf_probe
guard_resume:
    mov [r9+GUARD_LOG], r11
    mov eax, [abs OBSERVE]
    mov [r9+OLD_ID], eax
    test eax, eax
    jnz unexpected
    jmp timer_open
; Sin retorno para un vector ajeno o marco incompatible.
local_df:
    mov dword [r9+ERRORS], 0xdf
unexpected:
    cli
    mov dword [r9+ACK], FAILED
    test r8d, r8d
    jnz park
    mov al, 'X'
    jmp publish

local_ud:
    lea rax, [ud_probe]
    mov edx, 1
    jmp resume_fault
local_gp:
    cmp qword [rsp], 0x38
    jne unexpected
    add rsp, 8
    lea rax, [gp_probe]
    mov edx, 2
    jmp resume_fault
local_pf:
    cmp qword [rsp], 0
    jne unexpected
    add rsp, 8
    mov rax, cr2
    cmp rax, r11
    jne unexpected
    mov [r9+CR2_LOG], rax
    lea rax, [pf_probe]
    mov edx, 4
resume_fault:
    lea rcx, [r9+FAULT_TOP-40]
    cmp rsp, rcx
    jne unexpected
    cmp [rsp], rax
    jne unexpected
    cmp qword [rsp+8], 8
    jne unexpected
    cmp qword [rsp+32], 16
    jne unexpected
    mov rcx, [r9+STACK_PTR]
    cmp [rsp+24], rcx
    jne unexpected
    test dword [rsp+16], 0x600
    jnz unexpected
    cmp edx, 4
    je .page
    add qword [rsp], 2
    jmp .return
.page:
    lea rax, [pf_resume]
    mov [rsp], rax
.return:
    add [r9+ERRORS], edx
    iretq

pf_probe:
    mov eax, [r11]
    jmp unexpected
pf_resume:
    cmp dword [r9+ERRORS], 7
    je guard_resume
    cmp dword [r9+ERRORS], 11
    jne unexpected
    jmp confirm_retire
