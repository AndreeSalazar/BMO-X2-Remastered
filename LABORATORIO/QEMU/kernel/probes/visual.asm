; Perfil visual aislado. Solo NASM, BSP, IF=DF=0. El verificador fija offsets.
bits 64
default rel
%define H 0xffffffff80000000
%define D (H + 4096)
%define BASE 2651
org H + BASE
%define TEXT ($$ - BASE)
%macro slot 1
    times (%1 - BASE) - ($ - $$) db 0xf4
%endmacro
%define ROW (D+336)
%define STRIDE (D+344)
%define PHYSICAL (D+352)
%define COUNT (D+360)
%define TIMES (D+368)
%define FAIL (TEXT+1569)
; AL entre 1 y 7, sin entrada externa. Preserva RSI/RDI del cliente en el llamador.
%macro mark 1
    mov al, %1
    call draw
%endmacro

; CR3 del cargador. Nunca conservar sus punteros al publicar CR3 propio.
visual_map:
    cmp rsp, H+16384
    jne reject
    mov r8, [abs D+96]
    mov r8, [r8+16]
    mov r8, [r8]
    cmp qword [r8+8], 512
    jb reject
    mov rdx, [r8+24]
    cmp rdx, 2048
    jb reject
    cmp rdx, 16384
    ja reject
    test dl, 3
    jnz reject
    mov [abs STRIDE], rdx
    mov rdi, [r8]
    shl rdx, 4
    add rdi, rdx
    jc reject
    mov [abs ROW], rdi
    mov r9, [abs D+312]
    test r9, r9
    jz reject
    mov r9, [r9+8]
    mov rax, r9
    shr rax, 47
    cmp eax, 0x1ffff
    jne reject
    test r9w, 4095
    jnz reject
    sub rdi, r9
    jc reject
    test dil, 3
    jnz reject
    jmp bound_strip
reject:
    mov al, '!'
    out 0xe9, al
.stop:
    hlt
    jmp .stop

; Entrada solo tras LGDT, LIDT, LTR y la inicializacion FX.
slot 2921
visual_launch:
    mark 3
    jmp TEXT+866

; Solo la espera larga del cliente de prueba. Nunca programar el PIT en metal.
slot 2944
visual_wait:
    cmp qword [rsp], 0x400143
    jne FAIL
    cmp qword [rsp+8], 0x23
    jne FAIL
    push rdx                  ; Alinear el marco de 40 bytes antes de CALL.
    push rdi
    push rsi
    mark 4
    cmp qword [abs D+680], 0x20001
    jne FAIL
    cmp dword [abs D+688], 0x10100
    jne FAIL
    cmp byte [abs D+539], 0
    jne FAIL
    mark 5
    cmp qword [abs D+664], 4096
    jb FAIL
    mark 6
    pop rsi
    pop rdi
    pop rdx
    jmp TEXT+1526

; RAX, RCX, RDX, RSI, RDI volatiles. 48x24. Registrar TSC previo a cada marca.
draw:
    movzx ecx, al
    lfence
    rdtsc
    lfence
    shl rdx, 32
    or rax, rdx
    mov [abs TIMES-8+rcx*8], rax
    shl ecx, 8
    lea rdi, [rcx+64]
    add rdi, [abs ROW]
    mov rdx, [abs STRIDE]
    sub rdx, 192
    mov eax, 0x24e8ce
    mov esi, 24
.row:
    mov ecx, 48
    rep stosd
    add rdi, rdx
    dec esi
    jnz .row
    ret

slot 3222
visual_fault:
    jmp check_frame
slot 3253
visual_reject:
    jmp reject
check_frame:
    cmp rsp, H+24576-48
    jne FAIL
    cmp rax, 0x400203
    jne FAIL
    cmp rcx, 5
    jne FAIL
    cmp rsi, H
    jne FAIL
    cmp qword [rsp+32], 0x402ff0
    jne FAIL
    cmp qword [rsp+40], 0x1b
    jne FAIL
    mark 7
    mov dh, 'P'
    jmp TEXT+859

; Ventana RW/NX supervisora limitada a las paginas de las filas 16..39.
; R13=PML4, R14=imagen, R12=CR3 prestado. Validar antes del primer PTE.
bound_strip:
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x80000008
    jb reject
    mov eax, 0x80000008
    cpuid
    movzx ecx, al
    cmp ecx, 52
    ja reject
    mov rax, [abs STRIDE]
    imul rax, 23
    lea rsi, [rdi+rax+2048]
    lea rax, [rsi-1]
    add rax, r9
    jc reject
    sub rax, r9
    shr rax, cl
    jnz reject
    and rdi, -4096
    jz reject
    lea rax, [r14+19*4096]
    cmp rdi, rax
    jae .root
    cmp rsi, r14
    ja reject
.root:
    cmp rdi, r12
    ja .valid
    cmp rsi, r12
    ja reject
.valid:
    sub rsi, rdi
    add esi, 4095
    shr esi, 12
    mov [abs COUNT], rsi
    mov [abs PHYSICAL], rdi
    mov eax, 1
    cpuid
    test edx, 16
    jz reject
    mark 1
    mov rcx, [abs COUNT]
    mov rax, [abs PHYSICAL]
    or rax, 0x1b
    bts rax, 63
    mov rdi, H+0x8080
.map:
    stosq
    add rax, 4096
    loop .map
    and qword [abs ROW], 4095
    add qword [abs ROW], H+0x10000
    mov cr3, r13
    mark 2
    jmp TEXT+628
slot 3663
visual_irq:
    jmp reject
slot 3723

; Segundo fragmento NASM. Reemplaza solo el comienzo de wait_peer.suspend.
section .hook follows=.text vstart=H+1719 align=1
    jmp near $$ + (2944 - 1719)   ; visual_wait, destino comprobado en el ELF.
    nop
