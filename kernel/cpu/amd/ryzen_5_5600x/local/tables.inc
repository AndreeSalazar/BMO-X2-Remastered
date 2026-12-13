; Cada CPU instala su propio CR3 (misma raiz), GDT, TSS e IDT.
; El registro y las IST se usan por la vista alta, RSP por alias con guarda.
local_tables:
    mov rax, [root_pa]
    mov cr3, rax
    mov eax, r8d
    shl eax, 13
    lea rsp, [rax+STACK_ALIAS+PAGE]
    mov [r9+STACK_PTR], rsp
    mov [r9+TAG], r8d
    mov rax, 0x00af9b000000ffff
    mov [r9+GDT+8], rax
    mov rax, 0x00cf93000000ffff
    mov [r9+GDT+16], rax
    lea rax, [r9+TSS]
    mov word [r9+GDT+24], 103
    mov [r9+GDT+26], ax
    shr rax, 16
    mov [r9+GDT+28], al
    mov byte [r9+GDT+29], 0x89
    shr eax, 8
    mov [r9+GDT+31], al
    mov dword [r9+GDT+32], -1
    mov word [r9+TSS+102], 104
    mov [r9+TSS+4], rsp
    lea rax, [r9+FAULT_TOP]
    mov [r9+TSS+36], rax
    add rax, DOUBLE_TOP-FAULT_TOP
    mov [r9+TSS+44], rax
    add rax, IRQ_TOP-DOUBLE_TOP
    mov [r9+TSS+52], rax
    sub rax, IRQ_TOP-NMI_TOP
    mov [r9+TSS+60], rax
    lea rdi, [r9+GDT]
%ifdef AMD_PAIR
    mov rax, 0x00cff3000000ffff
    mov [rdi+40], rax
    mov rax, 0x00affb000000ffff
    mov [rdi+48], rax
    mov word [r9+GDTR], 55
%else
    mov word [r9+GDTR], 39
%endif
    mov [r9+GDTR+2], rdi
    lea rdi, [r9+IDT]
    mov word [r9+IDTR], 1023
    mov [r9+IDTR+2], rdi
    lea rax, [unexpected]
    movzx eax, ax
    or eax, 8<<16
    mov edx, 0x80008e01
    shl rdx, 32
    or rax, rdx
    mov ecx, 64
.gate:
    stosq
    mov dword [rdi], -1
    add rdi, 8
    loop .gate
%macro gate 3
    lea rax, [%2]
    mov [r9+IDT+16*%1], ax
%if %3 != 1
    mov byte [r9+IDT+16*%1+4], %3
%endif
%endmacro
%ifdef AMD_PAIR
    gate 2, unexpected, 4
%else
    gate 2, force_retire, 4
%endif
    gate 6, local_ud, 1
    gate 8, local_df, 2
.gp_gate:
    gate 13, local_gp, 1
    gate 14, local_pf, 1
    gate 48, local_irq, 3
    gate 49, local_irq, 3
%ifdef AMD_PAIR
    gate 50, local_irq, 3
%endif
    lgdt [r9+GDTR]
    mov ax, 24
    ltr ax
    lidt [r9+IDTR]
    mov ax, 16
    mov ss, ax
    push 8
    lea rax, [local_tests]
    push rax
    retfq
