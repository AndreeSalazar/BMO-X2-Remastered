; Sonda 03. Paginas 1..12 privadas por ID, 13..16 tablas del MASTER.
; Conserva R15=CR3 de entrega en BSP hasta recuperar GOP con IF=0.
%define H 0xffffffff80000000
%define LAPIC (H+17*PAGE)
%define ALIAS (H+32*PAGE)
%define SLOT 1600
%define ACK 0
%define CMD 4
%define ID 8
%define COUNT 12
%define LIMIT 8
%ifdef CPU_RETIRE
%define TOP 2048
%else
%define TOP (PAGE-SLOT)
%endif
%ifdef CPU_RETIRE
    %define ROOT_PAGE 9
%ifdef CPU_ACTIVE
    %define END_PAGE 15
%elifdef CPU_ROUTE
    %define END_PAGE 15
%else
    %define END_PAGE 13
%endif
%else
    %define ROOT_PAGE 13
    %define END_PAGE 17
%endif
prepare_map:
    mov byte [failure], 0x20
    ; El MSR del BSP ya concuerda con MADT. Solo la ventana UC medida.
    cmp dword [apic_lo], 0xfee00900
    jne .bad
    xor edi, edi
.range:
    mov rsi, [r10+rdi*8]
    mov eax, 0xfee01000
    cmp [rsi], rax
    jae .exec
    sub eax, PAGE
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp rdx, rax
    jbe .advance
    cmp qword [rsi+16], 1
    jne .bad
.advance:
    inc edi
    cmp rdi, r9
    jb .range
.exec:
    mov rsi, [executable_address_response]
    test rsi, rsi
    jz .bad
    cmp qword [rsi+16], H
    jne .bad
    mov rbx, [rsi+8]
    test bx, PAGE-1
    jnz .bad
    cmp rbx, 0x100000
    jb .bad
    mov eax, 0xfee00000-END_PAGE*PAGE
    cmp rbx, rax
    ja .bad
    mov r15, cr3
    mov rax, r15
    sub rax, rbx
    cmp rax, END_PAGE*PAGE
    jae .map
.bad:
    jmp finish
.map:
    lea rax, [rbx+ROOT_PAGE*PAGE]
    mov [root_pa], rax
%ifdef CPU_ACTIVE
    add rax, PAGE+7
%else
    add rax, PAGE+3
%endif
    mov [root+511*8], rax
    add rax, PAGE
    mov [pdpt+510*8], rax
    add rax, PAGE
    mov [pd], rax
    lea rax, [rbx+1]
    mov [pt], rax
    bts rax, 63
    add rax, 2
    lea rdi, [pt+8]
%ifdef CPU_RETIRE
    ; Estado, seis paginas de puestos y prestamo. Solo PT queda editable.
    mov ecx, 8
.page:
    add rax, PAGE
    stosq
    loop .page
    add rax, 4*PAGE
    mov [pt+12*8], rax
%ifdef CPU_ACTIVE
    ; Dos vistas NX del buzon fisico 8. Solo la de usuario lleva U/S.
    sub rax, 4*PAGE
    mov [pt+16*8], rax
    add rax, 4
    mov [pt+15*8], rax
    lea rax, [rbx+14*PAGE+5]
    mov [pt+14*8], rax
    mov qword [pt+8*8], 0
    xor eax, eax
    mov [entered], rax
%else
    mov dword [loan], 0x600d
%endif
%else
    lea rsi, [pt+32*8]
    mov ecx, THREADS
.page:
    add rax, PAGE
    stosq
    mov [rsi], rax
    add rsi, 16
    loop .page
    ; Las tablas no son accesibles una vez instalado CR3.
    mov rax, 0x80000000fee0001b
    mov [pt+17*8], rax
%endif
    mov byte [failure], 0x30
    lea r14, [directory]
    mov ebp, THREADS-1
.release:
    mov rdi, [r14+rbp*8]
    cmp [rdi+CPU_ID], ebp
    jne .bad
    xor eax, eax
    lea rdx, [ipi_entry]
.send:
    lock cmpxchg [rdi+GOTO], rdx
    jne .bad
    dec ebp
    jnz .release
    xor r8d, r8d
    jmp slot

; Solo RDI del cargador. Antes de seleccionar una pila cotejar descriptor.
global ipi_entry
ipi_entry:
    cli
    cld
    mov r8d, [rdi+CPU_ID]
    lea eax, [r8-1]
    cmp eax, THREADS-1
    jae terminal
    lea r14, [directory]
    cmp [r14+r8*8], rdi
    jne terminal
slot:
    mov eax, r8d
%ifdef CPU_RETIRE
    shl eax, 11
    lea r9, [rax+H+2*PAGE]
%else
    shl eax, 12
    lea r9, [rax+H+PAGE+SLOT]
%endif
    lea rsp, [r9+TOP]
    mov [r9+ID], r8d
    test r8d, r8d
    jz .control
    check_vendor
    cmp eax, 1
    jb .bad
    mov r11d, eax
    mov eax, 1
    cpuid
    shr ebx, 24
    cmp ebx, r8d
    jne .bad
    cmp eax, [signature]
    jne .bad
    not edx
    test edx, 0x07810261
    jnz .bad
    cmp dword [origin], 11
    je .virtual
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x8000001e
    jb .bad
    mov eax, 0x80000001
    cpuid
    bt ecx, 22
    jnc .bad
    mov eax, 0x8000001e
.amd:
    cpuid
    cmp eax, r8d
    jne .bad
    mov eax, r8d
    shr eax, 1
    or ah, 1
    cmp ebx, eax
    jne .bad
    test ecx, 0x7ff
    jz .base
.reject_map:
.bad:
    mov dword [r9+ACK], -1
    test r8d, r8d
    jnz terminal
    jmp finish
.virtual:
    bt ecx, 31
    jnc .bad
    cmp r11d, 11
    jb .bad
    mov eax, 11
    xor ecx, ecx
    cpuid
    cmp edx, r8d
    jne .bad
    cmp eax, 1
    jne .bad
    cmp ebx, 2
    jne .bad
    cmp ecx, 0x100
    jne .bad
.base:
    mov ecx, 0x1b
    rdmsr
    test edx, edx
    jnz .bad
    cmp eax, 0xfee00800
    jne .bad
.control:
    mov rax, cr0
    bt eax, 16
    jnc .bad
    mov rax, cr4
    test eax, (1<<17)|(1<<12)|(1<<7)
    jnz .bad
    mov ecx, 0xc0000080
    rdmsr
    bt eax, 11
    jnc .bad
    mov ecx, 0x277
    rdmsr
    and eax, 0xff0000ff
    cmp eax, 6
    jne .bad
