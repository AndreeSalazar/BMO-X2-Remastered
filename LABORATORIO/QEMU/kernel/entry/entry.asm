bits 64
default rel

%include "entry/limine.inc"

global _start

section .text
_start:
    cli
    cld
    lea rsp, [stack_top]
    xor ebp, ebp
    cmp qword [base_revision + LIMINE_REV_ACK], 0
    jne .bad_revision

    mov rax, [framebuffer_response]
    test rax, rax
    jz .no_framebuffer
    cmp qword [rax + LIMINE_FB_COUNT], 0
    je .no_framebuffer
    mov rax, [rax + LIMINE_FB_ARRAY]
    test rax, rax
    jz .no_framebuffer
    mov rax, [rax]
    test rax, rax
    jz .no_framebuffer
    %include "entry/marker.inc"
    mov al, 'K'
    out 0xe9, al
    jmp install_paging_root
.bad_revision:
    mov al, 'B'
    jmp .stop
.no_framebuffer:
    mov al, 'F'
.stop:
    call .park
    jmp .idle
.park:
    out 0xe9, al
.idle:
    hlt
    jmp .idle

%include "memory/paging_root.inc"
%include "cpu/early_tables.inc"
%include "fault/early_faults.inc"
%include "abi/grants.inc"
%include "abi/first_client.inc"
%include "time/peer.inc"
%include "time/irq.inc"
%include "cpu/extended.inc"
%include "fault/peer.inc"
%include "memory/domain.inc"
%include "time/device_irq.inc"
%include "fault/sender.inc"
limine_requests
%include "memory/boot_stack.inc"
