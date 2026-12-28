; IDT R NX bajo el mapa propio. IST2 solo para #DF. Sin datos de CPL3.
tables:
    lea rax, [tss]
    mov [descriptor+2], ax
    shr rax, 16
    mov [descriptor+4], al
    shr eax, 8
    mov [descriptor+7], al
    lea rdi, [idt]
    lea rax, [fault]
    movzx eax, ax
    or eax, 8<<16
    mov edx, 0x80008e01
    shl rdx, 32
    or rax, rdx
    mov ecx, 256
.next:
    stosq
    mov dword [rdi], -1
    mov dword [rdi+4], 0
    add rdi, 8
    loop .next
    mov byte [idt+8*16+4], 2
    lea rax, [page_fault]
    mov [idt+14*16], ax
    lea rax, [expired]
    mov [idt+48*16], ax
    lea rax, [r14+6*PAGE]
    mov cr3, rax
    mov rsp, KSP
    lgdt [gdtr]
    lidt [idtr]
    mov ax, 0x28
    ltr ax
    mov ax, 16
    mov ss, ax
    push 8
    lea rax, [long_mode]
    push rax
    retfq
long_mode:
    ; Cliente entero sin SIMD. Forzar #NM para cualquier operacion FX.
    mov rax, cr0
    or eax, 8
    mov cr0, rax
    xor eax, eax
    mov ds, ax
    mov es, ax
    mov fs, ax
    mov gs, ax
    mov ecx, 0xc0000080
    rdmsr
    or eax, 1
    wrmsr
    mov ecx, 0xc0000081
    mov edx, 8
    xor eax, eax
    wrmsr
    inc ecx
    lea rax, [gate]
    mov rdx, rax
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    mov al, 0xff
    out 0x21, al
    out 0xa1, al
    mov r10, APIC
    mov dword [r10+0x350], 0x10000
    mov dword [r10+0x360], 0x10000
    mov dword [r10+0xf0], 0x13f
    mov dword [r10+0x80], 0
    mov dword [r10+0x3e0], 3
    mov dword [r10+0x320], 48
watchdog:
    mov dword [r10+0x380], 0x30000000
    jmp next_block
