bits 64
default rel
%include "entry/limine.inc"
%include "entry/requests.inc"
%include "display/layout.inc"
section .text
global _start
; BSP unico Q35. No liberar AP. Sin retorno a Limine ni direcciones de placa.
_start:
    cli
    cld
    lea rsp, [boot_top]
    cmp qword [base_revision+16], 0
    jne reject
    xor eax, eax
    cpuid
    cmp ebx, 0x68747541
    jne reject
    cmp edx, 0x69746e65
    jne reject
    cmp ecx, 0x444d4163
    jne reject
    mov eax, 1
    cpuid
    cmp eax, 0xa20f12
    jne reject
    bt ecx, 31
    jnc reject
    shr ebx, 16
    ; QEMU expone APIC 0 y contador logico cero con HTT desactivado.
    test ebx, ebx
    jne reject
    mov rax, cr4
    test eax, 0x61080
    jnz reject
    mov rax, cr0
    bt eax, 16
    jnc reject
    mov ecx, 0xc0000080
    rdmsr
    bt eax, 11
    jnc reject
    mov ecx, 0x277
    rdmsr
    and eax, 0xff0000ff
    cmp eax, 6
    jne reject
    mov ecx, 0x1b
    rdmsr
    test edx, edx
    jnz reject
    cmp eax, 0xfee00900
    jne reject
    mov rsi, [executable_address_response]
    test rsi, rsi
    jz reject
    lea rax, [_start]
    cmp [rsi+16], rax
    jne reject
    mov r14, [rsi+8]
    test r14w, PAGE-1
    jnz reject
    cmp r14, 0x100000
    jb reject
    cmp r14, RAM-END_PAGE*PAGE
    ja reject
    mov [physical], r14
    jmp loan
reject:
    mov al, 'B'
    jmp stop
%include "display/loan.inc"
%include "display/map.inc"
%include "display/cpu.inc"
%include "display/turn.inc"
%include "display/present.inc"
%ifdef ASSET_BYTES
    %include "display/read_asset.inc"
%endif
code_end:
%include "display/state.inc"
