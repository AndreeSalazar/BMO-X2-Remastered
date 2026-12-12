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
    jmp .stop
.bad_revision:
    mov al, 'B'
    jmp .stop
.no_framebuffer:
    mov al, 'F'
.stop:
    call .park
    ud2
.park:
    out 0xe9, al
.idle:
    hlt
    jmp .idle

limine_requests
%include "memory/boot_stack.inc"
