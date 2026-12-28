; BSP antes de CR3. R9/R10 mapa ordenado, R13 CR3, R14 base del ELF.
; Conservar R13/R14. Sin pila. Solo se usan cuatro paginas de RAM util.
map_services:
    mov eax, 0xfee00000
    cmp [lapic_pa], rax
    jne bad_acpi
    mov eax, 0xfed00000
    cmp [hpet_pa], rax
    jne bad_acpi
    ; Excluir RAM, ACPI y framebuffer de las dos ventanas de reloj.
    xor edi, edi
.scan:
    mov rsi, [r10+rdi*8]
    mov rax, [rsi]
    mov rdx, [rsi+8]
    add rdx, rax
    jc bad_acpi
    cmp qword [rsi+16], 1
    je .next
    mov ecx, 0xfed00000
    cmp rdx, rcx
    jbe .candidate
    add ecx, PAGE
    cmp rax, rcx
    jb bad_acpi
    mov ecx, 0xfee00000
    cmp rdx, rcx
    jbe .next
    add ecx, PAGE
    cmp rax, rcx
    jb bad_acpi
    jmp .next
.candidate:
    cmp qword [rsi+16], 0
    jne .next
    cmp rax, 0x100000
    jb .next
    test ax, PAGE-1
    jnz .next
    cmp qword [rsi+8], 4*PAGE
    jb .next
    ; Nunca tomar memoria del ELF, de las tablas activas ni del cargador.
    lea rbx, [r14+17*PAGE]
    cmp rax, rbx
    jae .outside
    cmp rdx, r14
    ja .next
.outside:
    cmp r12, rax
    jb .choose
    cmp r12, rdx
    jb .next
.choose:
    mov [pool_pa], rax
    ; Conservar la direccion fisica del descriptor para el cotejo QMP.
    sub rsi, r11
    jc bad_acpi
    mov [pool_source], rsi
.next:
    inc edi
    cmp rdi, r9
    jb .scan
    cmp qword [pool_pa], 0
    je bad_acpi
    lea rdi, [paging_pt+13*8]
    mov rdx, (1<<63)|0x1b
    mov rax, [lapic_pa]
    or rax, rdx
    stosq
    mov rax, [hpet_pa]
    or rax, rdx
    stosq
    lea rax, [r14+15*PAGE+1]
    bts rax, 63
    stosq
    lea rax, [r14+16*PAGE+1]
    stosq
    mov rax, [pool_pa]
    or al, 3
    bts rax, 63
    mov ecx, 4
.alias:
    stosq
    add rax, PAGE
    loop .alias
    jmp publish_root
