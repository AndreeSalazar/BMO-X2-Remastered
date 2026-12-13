; Entrada de integracion solo Q35. Una CPU. Sin HHDM tras publicar CR3.
bits 64
default rel
%define INPUT_PAIR 1
; Unicamente el perfil de puente Q35 tiene cuatro paginas de DTE.
%ifdef INPUT_BRIDGE
    %define DTE_EXTRA 3
%else
    %define DTE_EXTRA 0
%endif
%define AUX_FRAME (22+DTE_EXTRA)
%define INPUT_FRAMES (AUX_FRAME+1)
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
    ; Antes del primer RDMSR. Un solo BSP, sin depender del fabricante.
.cpu:
    mov eax, 1
    cpuid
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

%include "memory/domain.inc"
%include "time/device_irq.inc"
%include "input/gate.inc"
%include "input/transfer.inc"
%include "input/lifetime.inc"
%include "input/schedule.inc"
%ifdef INPUT_BRIDGE
%include "input/route.inc"
%endif
critical_end:
section .aux progbits alloc exec nowrite align=16
aux_begin:
%include "input/clock.inc"
%include "input/irq.inc"
%include "input/acpi.inc"
%include "input/pci.inc"
%include "input/reset.inc"
%include "input/queue.inc"
%include "input/rebuild.inc"
aux_end:
; Limine base 4. El RSDP es virtual. Los enlaces de XSDT son fisicos.
section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 4
%macro request 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq %2, %3, 0
%1: dq 0
%endmacro
request framebuffer_response, 0x9d5827dcd881dd75, 0xa3148604f6fab11b
request executable_address_response, 0x71ba76863cc55f63, 0xb2644a48c516a487
request direct_response, 0x48dcf1cb8ad2b852, 0x63984e959a98244b
request memory_response, 0x67cf3d9d378a806f, 0xe304acdfc50c3c62
request rsdp_response, 0xc5e77b6b397e7b43, 0x27637845accdcf3c
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62

%include "memory/boot_stack.inc"
%include "input/state.inc"
