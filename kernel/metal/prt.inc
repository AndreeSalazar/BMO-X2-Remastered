; Solo el formato conocido del Ryzen. Leer la DSDT en RAM ACPI, sin AML
; ejecutable. Preserva R9..R11, sin anidar llamadas. Fallo en etapa 03.
match_prt:
    mov rax, [fadt]
    test rax, rax
    jz finish
    cmp dword [rax+4], 148
    jb finish
    mov rdx, [rax+140]
    test rdx, rdx
    jnz .extended
    mov edx, [rax+40]
.extended:
    mov rax, rdx
    mov ecx, 27833
    call span
    cmp dword [rsi], 'DSDT'
    jne finish
    cmp [rsi+4], ecx
    jne finish
    call checksum
.packages:
    lea rbp, [prt_a]
    lea rdi, [candidates]
    mov r12d, 2
.device:
    mov eax, [rbp]
    lea rbx, [rsi+rax]
    cmp word [rbx], 0x825b
    jne finish
    cmp dword [rbx+9], '_ADR'
    jne finish
    mov eax, [rbp+4]
    cmp [rbx+14], eax
    jne finish
    cmp word [rbx+34], 0x1614
    jne finish
    cmp dword [rbx+36], '_PRT'
    jne finish
    cmp dword [rbx+43], 'PICM'
    jne finish
    cmp byte [rbx+47], 0xa4
    jne finish
    mov edx, [rbp+12]
    cmp [rbx+48], edx
    jne finish
    mov eax, [rbp+8]
    lea rbx, [rsi+rax]
    cmp byte [rbx], 8
    jne finish
    cmp [rbx+1], edx
    jne finish
    cmp dword [rbx+5], 0x12042c12
    jne finish
    add rbx, 8
    xor ecx, ecx
.pin:
    cmp byte [rbx], 0x12
    jne finish
    cmp dword [rbx+2], 0xffff0b04
    jne finish
    mov al, 9
    cmp cl, 2
    jb .short
    cmp byte [rbx+6], 10
    jne finish
    inc al
.short:
    cmp [rbx+1], al
    jne finish
    movzx eax, al
    add rbx, rax
    cmp [rbx-3], cl
    jne finish
    cmp word [rbx-2], 0x0a00
    jne finish
    mov al, [rbx]
    cmp al, [rdi]
    jne finish
    inc rdi
    inc rbx
    inc ecx
    cmp ecx, 4
    jb .pin
    add rbp, 16
    dec r12d
    jnz .device
    jmp paging
