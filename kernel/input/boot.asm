; Entrada de integracion solo Q35. Una CPU. Sin HHDM tras publicar CR3.
bits 64
default rel
%define INPUT_PAIR 1
%define H 0xffffffff80000000
%define APIC (H+15*4096)
%define HPET (H+16*4096)
%define driver_bits (driver_limit+4)
%define reader_bits (reader_limit+4)
%define QUANTUM 625000
%define DEADLINE (8*QUANTUM)
%include "entry/limine.inc"
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [base_revision+16], 0
    jne .no_framebuffer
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
    mov al, 'K'
    out 0xe9, al
    mov qword [domain_handle], 0x10003
    jmp install_paging_root
.no_framebuffer:
    jmp domain_stop
%include "memory/paging_root.inc"
%include "cpu/early_tables.inc"
section .text
wake_fault:
    mov eax, 1
    cpuid
    test edx, 1<<9
    jz domain_stop
    and edx, 0x07000000
    cmp edx, 0x07000000
    jne domain_stop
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
    cmp eax, 0xfee00900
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

%include "memory/domain.inc"
%include "time/device_irq.inc"
%include "input/gate.inc"
%include "input/transfer.inc"
%include "input/lifetime.inc"
%include "input/schedule.inc"
critical_end:
section .aux progbits alloc exec nowrite align=16
aux_begin:
%include "input/clock.inc"
%include "input/irq.inc"
aux_end:
limine_requests
%include "memory/boot_stack.inc"
%include "input/state.inc"
