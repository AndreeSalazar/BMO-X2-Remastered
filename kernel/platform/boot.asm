bits 64
default rel
%include "entry/limine.inc"
%define H 0xffffffff80000000
%define HPET (H+0xd000)
%define APIC (H+0xc000)
%define SNAP 0x404000
%define WAIT_PENDING 1
%define WAIT_WORKER 2
%define WAIT_IDLE 3
%define WAIT_DONE 4

section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    xor ebp, ebp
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
    mov r15, rax
    %include "entry/marker.inc"
    mov al, 'K'
    out 0xe9, al
    jmp install_paging_root
.no_framebuffer:
    mov al, 'F'
    jmp stop
%include "memory/paging_root.inc"
section .aux progbits alloc exec nowrite align=4096
%include "platform/tables.inc"
%include "platform/watch.inc"
section .text
%include "platform/map.inc"
%include "cpu/early_tables.inc"
section .text
%include "platform/gate.inc"
%include "platform/peer.inc"
%include "platform/tick.inc"
%include "platform/schedule.inc"
%include "platform/blocked.inc"
section .aux
%include "platform/sleep.inc"
%include "platform/state.inc"
%include "memory/boot_stack.inc"
