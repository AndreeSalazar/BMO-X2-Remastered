%include "entry/limine.inc"
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [base_revision+16], 0
    jne .no_framebuffer
%ifndef INPUT_UNIFIED
    mov rax, [framebuffer_response]
    test rax, rax
    jz .no_framebuffer
    cmp qword [rax+8], 0
    je .no_framebuffer
    mov rax, [rax+16]
    test rax, rax
    jz .no_framebuffer
    mov rax, [rax]
    test rax, rax
    jz .no_framebuffer
    %include "entry/marker.inc"
%endif
    mov al, 'K'
    out 0xe9, al
    ; Antes del primer RDMSR. Un solo BSP. INPUT_PARKED exige firma y fabricante.
.cpu:
%ifdef INPUT_PARKED
    xor eax, eax
    inc eax
    cpuid
    cmp eax, 0x00a20f12
    jne .no_framebuffer
%else
    mov eax, 1
    cpuid
%endif
    ; FPU, MSR, PAE, APIC, PAT, MMX, FXSR, SSE y SSE2.
    not edx
    test edx, 0x07810261
    jne .no_framebuffer
    mov eax, 0x80000001
    cpuid
    ; SYSCALL, NX y modo largo.
    not edx
    test edx, 0x20100800
    jne .no_framebuffer
    mov qword [domain_handle], 0x10003
    jmp install_paging_root
.no_framebuffer:
    jmp domain_stop
%include "memory/paging_root.inc"
%include "cpu/early_tables.inc"
section .text
wake_fault:
    mov rax, cr0
    test eax, 12
    jnz domain_stop
    mov rax, cr4
    test eax, (1<<18)|(1<<21)
    jnz domain_stop
    or eax, 0x600
    mov cr4, rax
    mov ecx, 0x1b
    rdmsr
    xor eax, 0x900
    cmp eax, [lapic_pa]
    jne domain_stop
    test edx, edx
    jnz domain_stop
    mov ecx, 0x277
    rdmsr
    shr eax, 24
    jnz domain_stop
    ; Normalizar SS y CS de entrega antes de la primera IRQ, 16 B.
    mov ax, 0x10
    mov ss, ax
    push 8
    lea rax, [clock_open]
    push rax
    retfq
prepare_client:
    jmp domain_stop
