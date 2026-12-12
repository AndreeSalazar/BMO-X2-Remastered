; BSP antes de CR3. Limine es confiable para sus descriptores, no para ACPI.
; R12..R15 preservados. R9/R10 mapa, R11 HHDM. Pila maxima 16 B con CALL y RBX.
domain_map:
    mov rax, [direct_response]
    test rax, rax
    jz bad_acpi
    mov r11, [rax+8]
    mov rax, r11
    shr rax, 47
    cmp eax, 0x1ffff
    jne bad_acpi
    test r11w, 4095
    jnz bad_acpi
    mov rax, [memory_response]
    test rax, rax
    jz bad_acpi
    mov r9, [rax+8]
    mov r10, [rax+16]
    test r10, r10
    jz bad_acpi
    test r9, r9
    jz bad_acpi
    cmp r9, 1024
    ja bad_acpi
    ; Validar extremos una vez. El perfil xAPIC solo admite hueco o reservado.
    xor edi, edi
.ranges:
    mov rbx, [r10+rdi*8]
    test rbx, rbx
    jz bad_acpi
    mov rax, [rbx]
    mov rdx, [rbx+8]
    test rdx, rdx
    jz bad_acpi
    add rdx, rax
    jc bad_acpi
    mov ecx, 0xfed00000
    cmp rdx, rcx
    jbe .advance
    add ecx, PAGE
    cmp rax, rcx
    jae .lapic
    cmp qword [rbx+16], 1
    jne bad_acpi
.lapic:
    mov ecx, 0xfee00000
    cmp rdx, rcx
    jbe .advance
    add ecx, PAGE
    cmp rax, rcx
    jae .advance
    cmp qword [rbx+16], 1
    jne bad_acpi
.advance:
    inc edi
    cmp rdi, r9
    jb .ranges
    mov rax, [rsdp_response]
    test rax, rax
    jz bad_acpi
    mov rax, [rax+8]
    sub rax, r11
    jc bad_acpi
    test al, 3
    jnz bad_acpi
    mov ecx, 36
    call acpi_span
    mov rax, 'RSD PTR '
    cmp [rsi], rax
    jne bad_acpi
    cmp byte [rsi+15], 2
    jb bad_acpi
    cmp dword [rsi+20], 36
    jne bad_acpi
    mov ecx, 20
    call checksum
    mov ecx, 36
    call checksum
    mov rax, [rsi+24]
    mov ecx, 36
    call acpi_span
    cmp dword [rsi], 'XSDT'
    jne bad_acpi
    mov ecx, [rsi+4]
    cmp ecx, 36+128*8
    ja bad_acpi
    cmp ecx, 44
    jb bad_acpi
    mov rax, rsi
    sub rax, r11
    call acpi_span
    mov ebp, ecx
    sub ebp, 36
    test ebp, 7
    jnz bad_acpi
    call checksum
    lea rbx, [rsi+36]
.scan:
    mov rax, [rbx]
    mov ecx, 36
    call acpi_span
    cmp dword [rsi], 'HPET'
    jne .fadt
    cmp dword [hpet_found], 0
    jne bad_acpi
    cmp dword [rsi+4], 56
    jne bad_acpi
    mov rax, [rbx]
    mov ecx, 56
    call acpi_span
    call checksum
    cmp byte [rsi+40], 0
    jne bad_acpi
    mov eax, 0xfed00000
    cmp [rsi+44], rax
    jne bad_acpi
    mov dword [hpet_found], 1
    jmp .next
.fadt:
    cmp dword [rsi], 'FACP'
    jne .madt
    ; Perfil ACPI de Q35. No aceptar puertos arbitrarios del firmware.
    cmp dword [pm_port], 0
    jne bad_acpi
    mov ecx, [rsi+4]
    cmp ecx, 220
    jb bad_acpi
    cmp ecx, PAGE
    ja bad_acpi
    mov rax, [rbx]
    call acpi_span
    call checksum
    test dword [rsi+112], 1<<20
    jnz bad_acpi
    cmp byte [rsi+91], 4
    jne bad_acpi
    cmp dword [rsi+76], 0x608
    jne bad_acpi
    cmp qword [rsi+212], 0
    je .legacy
    cmp qword [rsi+212], 0x608
    jne bad_acpi
    cmp word [rsi+208], 0x2001
    jne bad_acpi
    cmp byte [rsi+210], 0
    jne bad_acpi
.legacy:
    mov dword [pm_port], 0x608
    jmp .next
.madt:
    cmp dword [rsi], 'APIC'
    jne .next
    cmp qword [madt_size], 0
    jne bad_acpi
    mov ecx, [rsi+4]
    cmp ecx, 44
    jb bad_acpi
    cmp ecx, 4096
    ja bad_acpi
    mov [madt_size], rcx
    mov rax, [rbx]
    call acpi_span
    call checksum
    lea rdi, [copy]
    mov rcx, [madt_size]
    rep movsb
    lea rsi, [copy]
    mov rcx, [madt_size]
    cmp [rsi+4], ecx
    jne bad_acpi
    cmp dword [rsi], 'APIC'
    jne bad_acpi
    call checksum
    mov eax, [rsi+36]
    mov [lapic_pa], rax
.next:
    add rbx, 8
    sub ebp, 8
    jnz .scan
    cmp qword [madt_size], 0
    je bad_acpi
    cmp dword [pm_port], 0x608
    jne bad_acpi
    cmp dword [hpet_found], 1
    jne bad_acpi
    mov al, 'A'
    out 0xe9, al
    jmp map_platform

; RAX=PA, RCX=longitud validada >0. Exigir una sola region completa.
; R8=0 para ACPI, 7 para framebuffer. Rechazar extremos que desborden.
acpi_span:
    xor r8d, r8d
span:
    test rax, rax
    jz bad_acpi
    mov rdx, rax
    add rdx, rcx
    jc bad_acpi
    mov rsi, rdx
    add rsi, r11
    jc bad_acpi
    xor edi, edi
    xor esi, esi
.loop:
    mov rdx, [r10+rdi*8]
    test rdx, rdx
    jz bad_acpi
    mov rdx, [rdx]
    cmp rdx, rax
    jbe .before
    sub rdx, rax
    cmp rdx, rcx
    jb bad_acpi
    jmp .next
.before:
    neg rdx
    add rdx, rax
    push rbx
    mov rbx, [r10+rdi*8]
    cmp rdx, [rbx+8]
    jae .skip
    add rdx, rcx
    jc bad_acpi
    cmp rdx, [rbx+8]
    ja bad_acpi
    mov rdx, [rbx+16]
    test r8d, r8d
    jnz .frame
    cmp rdx, 2
    je .match
    cmp rdx, 3
    je .match
    cmp rdx, 8
    jne bad_acpi
    jmp .match
.frame:
    cmp rdx, 7
    jne bad_acpi
.match:
    inc esi
.skip:
    pop rbx
.next:
    inc edi
    cmp rdi, r9
    jb .loop
    cmp esi, 1
    jne bad_acpi
    lea rsi, [rax+r11]
    ret
checksum:
    xor eax, eax
.sum:
    add al, [rsi+rcx-1]
    loop .sum
    test al, al
    jnz bad_acpi
    ret
bad_acpi:
    mov al, '!'
    jmp stop
