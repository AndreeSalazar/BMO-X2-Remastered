; R9/R10 mapa, R11 HHDM. Solo accesos a regiones ACPI declaradas.
; Pila maxima 8 B, sin anidar. No aceptar tablas parciales o duplicadas.
inventory:
    ; Confirmar el prestamo antes de dibujar.
    mov rax, [direct_response]
    test rax, rax
    jz .bad
    mov r11, [rax+8]
    mov rax, r11
    shr rax, 47
    cmp eax, 0x1ffff
    jne .bad
    test r11w, PAGE-1
    jnz .bad
    mov rax, [memory_response]
    test rax, rax
    jz .bad
    mov r9, [rax+8]
    mov r10, [rax+16]
    test r10, r10
    jz .bad
    lea rax, [r9-1]
    cmp rax, 1023
    ja .bad
    xor edi, edi
    xor edx, edx
.range:
    mov rsi, [r10+rdi*8]
    test rsi, rsi
    jz .bad
    cmp [rsi], rdx
    jb .bad
    mov rdx, [rsi+8]
    test rdx, rdx
    jz .bad
    add rdx, [rsi]
    jc .bad
    inc edi
    cmp rdi, r9
    jb .range
    mov rax, [fb]
    sub rax, r11
    jc .bad
    imul rdx, [stride], FB_HEIGHT
    add rdx, rax
    jc .bad
    xor edi, edi
.screen:
    mov rsi, [r10+rdi*8]
    cmp qword [rsi+16], 7
    jne .advance
    cmp rax, [rsi]
    jb .advance
    mov rcx, [rsi]
    add rcx, [rsi+8]
    cmp rdx, rcx
    jbe .ready
.advance:
    inc edi
    cmp rdi, r9
    jb .screen
.bad:
    jmp blind
.ready:
    call draw
    mov rax, [direct_response]
    mov r11, [rax+8]
    mov rax, [memory_response]
    mov r9, [rax+8]
    mov r10, [rax+16]
    mov byte [stage], 2
    jmp .root
.reject:
    jmp finish
.root:
    mov rax, [rsdp_response]
    test rax, rax
    jz .reject
    mov rax, [rax+8]
    sub rax, r11
    jc .reject
    mov ecx, 36
    call span
    mov rax, 'RSD PTR '
    cmp [rsi], rax
    jne .reject
    cmp byte [rsi+15], 2
    jb .reject
    cmp dword [rsi+20], 36
    jne .reject
    call checksum
    mov ecx, 20
    call checksum
    mov r12, [rsi+24]
    mov rax, r12
    mov ecx, 36
    call span
    cmp dword [rsi], 'XSDT'
    jne .reject
    mov ebp, [rsi+4]
    sub ebp, 36
    cmp ebp, 8*128
    ja .reject
    test ebp, ebp
    jz .reject
    test bpl, 7
    jnz .reject
    lea ecx, [rbp+36]
    mov rax, r12
    call span
    call checksum
    lea rbx, [rsi+36]
.next:
    mov rax, [rbx]
    mov ecx, 36
    call span
    mov eax, [rsi]
%ifdef CPU_SURVEY
%ifdef CPU_BRANCH
    lea r12, [mcfg]
    cmp eax, 'MCFG'
    je .keep
%endif
%ifdef AMD_BOARD
    lea r12, [hpet_table]
    cmp eax, 'HPET'
    je .keep
%endif
    lea r12, [madt]
    cmp eax, 'APIC'
    jne .skip
%else
    lea r12, [ivrs]
    cmp eax, 'IVRS'
    je .keep
    lea r12, [madt]
    cmp eax, 'APIC'
    je .keep
    lea r12, [mcfg]
    cmp eax, 'MCFG'
    je .keep
    lea r12, [fadt]
    cmp eax, 'FACP'
    jne .skip
%endif
.keep:
    cmp qword [r12], 0
    jne finish
    mov ecx, [rsi+4]
    lea eax, [rcx-36]
    cmp eax, 512
    ja finish
    mov rax, [rbx]
    call span
    call checksum
    mov [r12], rsi
.skip:
    add rbx, 8
    sub ebp, 8
    jnz .next
%ifdef CPU_SURVEY
%ifdef CPU_BRANCH
    jmp check_window
%else
    jmp survey
%endif
%else
    mov byte [stage], 3
    mov rax, [mcfg]
    test rax, rax
    jz finish
    cmp dword [rax+4], 60
    jne finish
    mov rax, [rax+44]
    mov [ecam], rax
    lea rdi, [q35_tables]
    mov edx, 0xe0000000
    cmp rax, rdx
    je .match
    lea rdi, [zen_tables]
    mov edx, 0xf0000000
    cmp rax, rdx
    jne finish
    mov byte [profile], 1
.match:
    lea rbx, [tables]
    mov ebp, 3
.body:
    mov rsi, [rbx]
    test rsi, rsi
    jz finish
    movzx ecx, word [rdi]
    lea eax, [rcx+36]
    cmp [rsi+4], eax
    jne finish
    add rdi, 2
    add rsi, 36
    repe cmpsb
    jne finish
    add rbx, 8
    dec ebp
    jnz .body
    mov rax, [ivrs]
    mov rdx, [rax+56]
    mov [unit], rdx
.choose:
    cmp byte [profile], 0
    jne match_prt
    jmp paging
%endif

; RAX fisica, ECX cantidad 1..27833. Devuelve RSI y conserva RCX.
span:
    mov r8, rax
    add r8, rcx
    jc finish
    mov rdx, r8
    add rdx, r11
    jc finish
    xor edi, edi
.next:
    mov rsi, [r10+rdi*8]
    cmp rax, [rsi]
    jb finish
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp r8, rdx
    jbe .found
    inc edi
    cmp rdi, r9
    jb .next
    jmp finish
.found:
    mov rdx, [rsi+16]
    cmp rdx, 2
    je .ok
    cmp rdx, 3
    je .ok
    cmp rdx, 8
    jne finish
.ok:
    lea rsi, [rax+r11]
    ret
checksum:
    xor eax, eax
.next:
    add al, [rsi+rcx-1]
    loop .next
    test al, al
    jnz finish
    ret
