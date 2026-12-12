bits 64
default rel

global _start

section .text
_start:
    cli
    cld
    lea rsp, [stack_top]
    xor ebp, ebp
    cmp qword [base_revision + 16], 0
    jne .bad_revision

    mov rax, [framebuffer_response]
    test rax, rax
    jz .no_framebuffer
    cmp qword [rax + 8], 0
    je .no_framebuffer
    mov rax, [rax + 16]
    test rax, rax
    jz .no_framebuffer
    mov rax, [rax]
    test rax, rax
    jz .no_framebuffer
    cmp qword [rax + 8], 64
    jb .no_framebuffer
    cmp qword [rax + 16], 40
    jb .no_framebuffer
    cmp word [rax + 32], 32
    jne .no_framebuffer
    cmp dword [rax + 34], 0x08100801
    jne .no_framebuffer
    cmp word [rax + 38], 0x0808
    jne .no_framebuffer
    cmp byte [rax + 40], 0
    jne .no_framebuffer
    mov rdx, [rax + 24]
    cmp rdx, 256
    jb .no_framebuffer
    cmp rdx, 0x100000
    ja .no_framebuffer
    mov rdi, [rax]
    test rdi, rdi
    jz .no_framebuffer
    mov rsi, rdx
    shl rsi, 4
    lea rdi, [rdi + rsi + 64]
    mov eax, 0x0024e8ce
    mov esi, 24
    sub rdx, 48 * 4
.row:
    mov ecx, 48
    rep stosd
    add rdi, rdx
    dec esi
    jnz .row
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

section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x9d5827dcd881dd75, 0xa3148604f6fab11b, 0
framebuffer_response:
    dq 0
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62

section .bss nobits alloc write align=16
stack_bottom:
    resb 4096
stack_top:
