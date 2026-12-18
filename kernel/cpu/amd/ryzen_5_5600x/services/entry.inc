; Sonda 04. BSP con IF=DF=0. Validar GOP antes de inventario.
%define CPU_SURVEY 1
%define CPU_AP 1
%define ROWS 14
%define exec_response executable_address_response
%define COLS 32
%define FB_WIDTH (COLS*16)
%define FB_HEIGHT (ROWS*24)
%include "entry/limine.inc"
%include "entry/requests.inc"
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [base_revision+16], 0
    jne blind
    mov rax, [framebuffer_response]
    test rax, rax
    jz blind
    cmp qword [rax+8], 0
    je blind
    mov rax, [rax+16]
    test rax, rax
    jz blind
    mov rax, [rax]
    test rax, rax
    jz blind
    cmp qword [rax+LimineFramebuffer.width], FB_WIDTH
    jb blind
    cmp qword [rax+LimineFramebuffer.height], FB_HEIGHT
    jb blind
    cmp word [rax+LimineFramebuffer.bpp], 32
    jne blind
    cmp dword [rax+LimineFramebuffer.memory_model], 0x08100801
    jne blind
    cmp word [rax+LimineFramebuffer.green_shift], 0x0808
    jne blind
    cmp byte [rax+LimineFramebuffer.blue_shift], 0
    jne blind
    mov rdx, [rax+LimineFramebuffer.pitch]
    cmp rdx, FB_WIDTH*4
    jb blind
    cmp rdx, 0x100000
    ja blind
    test dl, 3
    jnz blind
    mov rdi, [rax+LimineFramebuffer.address]
    test rdi, rdi
    jz blind
    imul rcx, rdx, FB_HEIGHT
    add rcx, rdi
    jc blind
    mov [fb], rdi
    mov [stride], rdx
    mov rax, cr3
    mov [old_root], rax
    jmp inventory
blind:
    mov al, 'F'
halt:
    out 0xe9, al
.idle:
    hlt
    jmp .idle
