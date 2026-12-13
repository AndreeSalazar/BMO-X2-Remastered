; Limine v4, BSP IF=DF=0. Antes de CR3. R13/R14 y RSP preservados.
; R9/R10 describen el mapa, R11=HHDM. Los otros registros y flags
; son temporales. Las llamadas no se anidan. Maximo 8 B de pila.
%ifdef INPUT_PARKED
%include "cpu/amd/ryzen_5_5600x/topology/parked.inc"
%endif
inventory:
    mov rax, [direct_response]
    test rax, rax
    jz .reject_map
    mov r11, [rax+8]
    mov rax, r11
    shr rax, 47
    cmp eax, 0x1ffff
    jne .reject_map
    test r11w, PAGE-1
    jnz .reject_map
    mov rax, [memory_response]
    test rax, rax
    jz .reject_map
    mov r9, [rax+8]
    mov r10, [rax+16]
    test r10, r10
    jz .reject_map
    test r9, r9
    jz .reject_map
    cmp r9, 1024
    ja .reject_map
    xor edi, edi
    xor edx, edx
.range:
    mov rsi, [r10+rdi*8]
    test rsi, rsi
    jz .reject_map
    cmp [rsi], rdx
    jb .reject_map
    mov rdx, [rsi+8]
    test rdx, rdx
    jz .reject_map
    add rdx, [rsi]
    jc .reject_map
    inc edi
    cmp rdi, r9
    jb .range
    jmp .root
.reject_map:
    jmp bad_acpi
.root:
%ifdef INPUT_PARKED
.vendor:
    check_vendor
%endif
    mov rax, [rsdp_response]
    test rax, rax
    jz .bad
    mov rax, [rax+8]
    sub rax, r11
    jc .bad
    test al, 3
    jnz .bad
    mov [rsdp_pa], rax
    mov ecx, 36
    call acpi_span
    mov rax, 'RSD PTR '
    cmp [rsi], rax
    jne .bad
    cmp byte [rsi+15], 2
    jb .bad
    cmp dword [rsi+20], 36
    jne .bad
    mov ecx, 20
    call table_sum
    mov ecx, 36
    call table_sum
    mov rax, [rsi+24]
    mov [xsdt_pa], rax
    mov ecx, 36
    call acpi_span
    cmp dword [rsi], 'XSDT'
    jne .bad
    mov ecx, [rsi+4]
    cmp ecx, 44
    jb .bad
    cmp ecx, 36+8*128
    ja .bad
    mov ebp, ecx
    sub ebp, 36
    test bpl, 7
    jnz .bad
    mov rax, [xsdt_pa]
    call acpi_span
    call table_sum
    lea rbx, [rsi+36]
    jmp .scan
.bad:
    jmp bad_acpi
.scan:
    mov rax, [rbx]
    mov ecx, 36
    call acpi_span
    mov ecx, [rsi+4]
    cmp ecx, 36
    jb .bad
    cmp ecx, 65536
    ja .bad
    mov rax, [rbx]
    call acpi_span
    call table_sum
    mov eax, [rsi]
    cmp eax, 'APIC'
    je .madt
    cmp eax, 'HPET'
    je .hpet
    cmp eax, 'IVRS'
    jne .next
    lea rdi, [ivrs_pa]
    jmp .record
.hpet:
    cmp dword [rsi+4], 56
    jne .bad
    cmp byte [rsi+40], 0
    jne .bad
    mov eax, [rsi+36]
    mov [hpet_id], eax
    mov rax, [rsi+44]
    mov [hpet_pa], rax
    lea rdi, [hpet_table]
    jmp .record
.madt:
    lea rdi, [madt_pa]
.record:
    cmp qword [rdi], 0
    jne .bad
    mov rax, [rbx]
    mov [rdi], rax
.next:
    add rbx, 8
    sub ebp, 8
    jnz .scan
    cmp qword [ivrs_pa], 0
    je .reject_madt
    cmp qword [hpet_table], 0
    je .reject_madt
    mov rsi, [madt_pa]
    test rsi, rsi
    jz .reject_madt
    add rsi, r11
    mov ebp, [rsi+4]
    sub ebp, 44
    jb .reject_madt
    ; Perfil ordinario con una CPU. La variante de doce exige BSP 0.
%ifdef INPUT_PARKED
.clear_lapic:
    xor r8d, r8d
%endif
    cmp dword [rsi+40], 1
    jne .reject_madt
    mov eax, [rsi+36]
    mov [lapic_pa], rax
    add rsi, 44
.entry:
    cmp ebp, 2
    jb .reject_madt
    movzx ecx, byte [rsi+1]
    cmp ecx, ebp
    ja .reject_madt
    mov al, [rsi]
    test al, al
    jz .cpu
    cmp al, 1
    je .io
    cmp al, 2
    je .iso
    ; Solo NMI local en LINT1. Rechazar overrides LAPIC y x2APIC.
    cmp al, 4
    jne .reject_madt
    cmp ecx, 6
    jne .reject_madt
    cmp byte [rsi+5], 1
    jne .reject_madt
    jmp .advance
.reject_madt:
    jmp bad_acpi
.cpu:
    cmp ecx, 8
    jne .reject_madt
%ifdef INPUT_PARKED
    collect_lapic
%else
    cmp dword [rsi+4], 1
    jne .reject_madt
    mov al, [rsi+3]
    cmp al, 0xff
    je .reject_madt
    mov [bsp_id], al
    cmp byte [bsp_seen], 0
    jne .reject_madt
    inc byte [bsp_seen]
%endif
    jmp .advance
.io:
    cmp ecx, 12
    jne .reject_madt
    cmp qword [ioapic_pa], 0
    jne .reject_madt
    mov eax, [rsi+4]
    test eax, eax
    jz .reject_madt
    mov [ioapic_pa], rax
    jmp .advance
.iso:
    cmp ecx, 10
    jne .reject_madt
    cmp byte [rsi+2], 0
    jne .reject_madt
    movzx eax, byte [rsi+3]
    cmp eax, 15
    ja .reject_madt
    bts word [iso_seen], ax
    jc .reject_madt
    cmp [rsi+4], eax
    jne .advance
    cmp word [rsi+8], 13
    jne .advance
    bts word [iso_map], ax
.advance:
    add rsi, rcx
    sub ebp, ecx
    jnz .entry
%ifdef INPUT_PARKED
.parked:
    cmp r8d, 0xfff
%else
    cmp byte [bsp_seen], 1
%endif
    jne .reject_madt
    jmp find_usb

; RAX=base, RCX=longitud. RSI=tabla completa en una sola zona ACPI.
; Destruye RDX/RDI/R8 y flags. El mapa ya es ordenado y disjunto.
acpi_span:
    test rax, rax
    jz bad_acpi
    mov r8, rax
    add r8, rcx
    jc bad_acpi
    mov rdx, r8
    add rdx, r11
    jc bad_acpi
    xor edi, edi
.loop:
    mov rsi, [r10+rdi*8]
    cmp rax, [rsi]
    jb bad_acpi
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp r8, rdx
    jbe .found
    inc edi
    cmp rdi, r9
    jb .loop
    jmp bad_acpi
.found:
    mov rdx, [rsi+16]
    cmp rdx, 2
    je .ok
    cmp rdx, 3
    je .ok
    cmp rdx, 8
    jne bad_acpi
.ok:
    lea rsi, [rax+r11]
    ret

; RSI=tabla, RCX en 1..65536. Destruye RAX/RCX y flags.
table_sum:
    xor eax, eax
.sum:
    add al, [rsi+rcx-1]
    loop .sum
    test al, al
    jnz bad_acpi
    ret
bad_acpi:
    mov al, 'A'
    out 0xe9, al
    jmp domain_stop
