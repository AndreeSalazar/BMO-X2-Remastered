; R8D ID, R9 puesto, R10 xAPIC, R11 tope de pila. IF=0 en la transicion.
%define GDT 32
%ifdef CPU_ACTIVE
%define GDTR 208
%define IDTR 218
%else
%define GDTR 72
%define IDTR 82
%endif
%define TSS 96
%define IDT 448
%ifdef CPU_RETIRE
%define FAULT 1152
%define DOUBLE 1344
%define NMI 1536
%define IRQ 1728
%if IDT+32*16 > FAULT-128 || IRQ+128 > TOP
    %error "puesto insuficiente"
%endif
%else
%define FAULT 1664
%define DOUBLE 1856
%define NMI 2048
%define IRQ 2240
%if SLOT+TOP != PAGE || IDT+64*16 > FAULT-128 || IRQ+128 > TOP
    %error "pilas superpuestas"
%endif
%endif
install:
    mov rax, [root_pa]
    mov cr3, rax
%ifdef CPU_RETIRE
    mov r11, rsp
%else
    mov eax, r8d
    shl eax, 13
    lea r11, [rax+ALIAS+PAGE]
    mov rsp, r11
%endif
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
    lea rdi, [r9+TSS]
    mov word [rdi+102], 104
    mov [rdi+4], rsp
    lea rax, [r9+FAULT]
    mov [rdi+36], rax
    add rax, DOUBLE-FAULT
    mov [rdi+44], rax
    add rax, NMI-DOUBLE
    mov [rdi+52], rax
    add rax, IRQ-NMI
    mov [rdi+60], rax
    lea rdi, [r9+GDT]
%ifdef CPU_ACTIVE
    mov rax, 0x00affb000000ffff
    mov [r9+GDT+40], rax
    mov rax, 0x00cff3000000ffff
    mov [r9+GDT+48], rax
    mov word [r9+GDTR], 55
%else
    mov word [r9+GDTR], 39
%endif
    mov [r9+GDTR+2], rdi
    lea rdi, [r9+IDT]
%ifdef CPU_RETIRE
    mov word [r9+IDTR], 511
%else
    mov word [r9+IDTR], 1023
%endif
    mov [r9+IDTR+2], rdi
    lea rax, [fault]
    movzx eax, ax
    or eax, 8<<16
    mov edx, 0x80008e01
    shl rdx, 32
    or rax, rdx
%ifdef CPU_RETIRE
    mov ecx, 32
%else
    mov ecx, 64
%endif
.gate:
    stosq
    mov dword [rdi], -1
    add rdi, 8
    loop .gate
    mov byte [r9+IDT+8*16+4], 2
    mov byte [r9+IDT+2*16+4], 3
%ifdef CPU_RETIRE
%ifdef CPU_ACTIVE
    lea rax, [task_return]
    mov [r9+IDT+31*16], ax
    mov word [r9+IDT+31*16+4], 0xee04
%endif
    lea rax, [confirm_fault]
    mov [r9+IDT+14*16], ax
%else
    lea rax, [expired]
    mov [r9+IDT+49*16], ax
    mov byte [r9+IDT+49*16+4], 4
    lea rax, [interrupt]
    mov [r9+IDT+50*16], ax
    mov byte [r9+IDT+50*16+4], 4
%endif
    lgdt [r9+GDTR]
    mov ax, 24
    ltr ax
    lidt [r9+IDTR]
    mov ax, 16
    mov ss, ax
    push 8
    lea rax, [open_local]
    push rax
    retfq

%ifndef CPU_RETIRE
open_local:
    mov r10, LAPIC
    mov eax, [r10+0x20]
    shr eax, 24
    cmp eax, r8d
    jne fault
    cmp dword [r10+0x80], 0
    jne fault
    mov eax, [r10+0x30]
    shr eax, 16
    cmp al, 5
    jb fault
    mov ecx, 0x100
.scan:
    mov eax, [r10+rcx]
    or eax, [r10+rcx+0x100]
    jnz fault
    add ecx, 16
    cmp ecx, 0x180
    jb .scan
    ; El BSP mantiene IF cerrado. Solo los AP abren la ventana STI HLT.
    mov eax, 0x10000
    mov [r10+0x320], eax
    mov [r10+0x330], eax
    mov [r10+0x340], eax
    mov [r10+0x350], eax
    mov [r10+0x360], eax
    mov [r10+0x370], eax
    mov dword [r10+0xf0], 0x13f
    test r8d, r8d
    jz dispatch
    mov dword [r10+0x3e0], 3
    mov dword [r10+0x320], 49
    xor ebp, ebp
sleep:
    inc ebp
    cmp ebp, LIMIT+1
    je .stop
    ; Respaldo terminal sin calibrar. No produce un acuse de IPI.
    mov dword [r10+0x380], 0x8000000
    mov [r9+ACK], ebp
    sti
    hlt
awake:
    cli
    jmp sleep
sleep.stop:
    mov dword [r10+0x320], 0x10031
    mov [r9+ACK], ebp
    jmp terminal

; Solo se acepta una IPI fija 50 con el turno correcto en IST4.
interrupt:
    lea rax, [r9+IRQ-40]
    cmp rsp, rax
    jne fault
    lea rax, [awake]
    cmp [rsp], rax
    jne fault
    cmp qword [rsp+8], 8
    jne fault
    cmp [rsp+24], r11
    jne fault
    cmp qword [rsp+32], 16
    jne fault
    mov eax, [rsp+16]
    and eax, 0x600
    cmp eax, 0x200
    jne fault
    cmp dword [r10+0x110], 1<<18
    jne fault
    cmp [r9+CMD], ebp
    jne fault
    mov dword [r10+0x380], 0
    bt dword [r10+0x210], 17
    jc fault
    inc dword [r9+COUNT]
    mov dword [r10+0xb0], 0
    and byte [rsp+17], 0xfd
    iretq
expired:
    mov dword [r10+0x320], 0x10031
    mov dword [r10+0xb0], 0
    mov dword [r9+ACK], -3
    jmp terminal
fault:
    cli
    mov dword [r9+ACK], -2
    test r8d, r8d
    jnz terminal
    mov byte [failure], 0x50
    jmp close_map
terminal:
    hlt
    jmp terminal
%endif
