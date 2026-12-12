; Framebuffer prestado. Una franja supervisora para seis bloques de 48x24.
; BSP, IF=DF=0. R13 y R14 vivos hasta publicar CR3. Maximo 16 B.
map_platform:
    cmp qword [r15+8], 384
    jb bad_acpi
    mov rdx, [r15+24]
    cmp rdx, 1536
    jb bad_acpi
    cmp rdx, 16384
    ja bad_acpi
    test dl, 3
    jnz bad_acpi
    mov [stride], rdx
    imul rcx, rdx, 23
    add rcx, 1536
    shl rdx, 4
    mov rax, [r15]
    sub rax, r11
    jc bad_acpi
    add rax, rdx
    jc bad_acpi
    test al, 3
    jnz bad_acpi
    mov ebx, eax
    and ebx, 4095
    and rax, -4096
    add rcx, rbx
    add rcx, 4095
    and rcx, -4096
    mov r8d, 7
    call span
    shr ecx, 12
    lea rdi, [paging_pt+32*8]
    or rax, 0x1b
    bts rax, 63
.pages:
    stosq
    add rax, PAGE
    loop .pages
    add rbx, H+32*PAGE
    mov [row], rbx
    ; Alias de la PT supervisora y pagina IDT de solo lectura.
    lea rax, [r14+8*PAGE+3]
    bts rax, 63
    mov [paging_pt+8*8], rax
    add rax, 7*PAGE-2
    mov [paging_pt+15*8], rax
    ; Concesion inicial RO/NX de la copia, nunca el HHDM ni la pagina original.
    sub rax, PAGE-4
    mov [client_pt+4*8], rax
    ; Segunda pagina NASM RX, separada del subconjunto critico.
    lea rax, [r14+16*PAGE+1]
    mov [paging_pt+16*8], rax
    ; PD solo supervisora. B comparte RX, pero ni la pila ni la copia de A.
    lea rax, [r14+10*PAGE+3]
    bts rax, 63
    mov [paging_pt+10*8], rax
    lea rdi, [other_pt]
    xor eax, eax
    mov ecx, 1024
    rep stosq
    lea rax, [r14+12*PAGE+5]
    mov [other_pt], rax
    lea rax, [r14+18*PAGE+7]
    bts rax, 63
    mov [other_pt+16], rax
    mov cr3, r13
    mov al, 1
    call draw
    jmp install_early_tables

; AL=1..5 fijo. Sin pila local. Volatiles RAX/RSI/RDI/RCX/RDX y flags.
draw:
    movzx edi, al
    shl edi, 8
    add rdi, [row]
    add rdi, 64
    mov rdx, [stride]
    sub rdx, 192
    mov eax, 0x60ed94
    mov esi, 24
.row:
    mov ecx, 48
    rep stosd
    add rdi, rdx
    dec esi
    jnz .row
    ret
