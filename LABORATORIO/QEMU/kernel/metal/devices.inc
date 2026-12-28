; RBX=ventana. Resto volatil. Cotejar capacidad AMD-Vi antes de leer EFR.
; Cero escrituras en ECAM, IOMMU, tablas de dispositivos o redirecciones.
devices:
    mov byte [stage], 5
%ifdef FENCE
    ; Solo el laboratorio Q35 opta por este fabricante sintetico.
    cmp dword [profile], 0
    jne leave_map
    xor eax, eax
    cpuid
    cmp ebx, 'BMOX'
    jne leave_map
    cmp edx, '2Q35'
    jne leave_map
    cmp ecx, 'LAB1'
    jne leave_map
%endif
    cmp byte [profile], 0
    jne .physical
    mov eax, 1
    cpuid
    bt ecx, 31
    jnc leave_map
.physical:
    lea rbx, [root+(FRAMES-5)*PAGE]
    mov eax, [ecam]
    add eax, 16*PAGE
    cmp byte [profile], 0
    je .unit
    sub eax, 14*PAGE
.unit:
    call map_read
    cmp word [rbx], 0x1022
    jne leave_map
    cmp byte [rbx+0x40], 0x0f
    jne leave_map
    mov eax, [rbx+0x44]
    cmp dword [rbx+0x48], 0
    jne leave_map
    cmp byte [profile], 0
    jne .enabled
    ; Q35 1419h publica la base sin Enable en este modelo.
    cmp dword [rbx], 0x14191022
    jne leave_map
    jmp .check
.enabled:
    test al, 1
    jz leave_map
.check:
    and eax, -2
    cmp eax, [unit]
    jne leave_map
    call map_read
    mov rax, [rbx+0x30]
    mov [live_efr], rax
    mov rdx, [rbx+0x18]
    mov [control], rdx
    cmp byte [profile], 0
    je .q35
    cmp rax, [zen_tables+2+108]
    jne leave_map
    jmp .io
.q35:
.compare:
    cmp rax, [q35_tables+2+104]
    jne leave_map
.io:
    mov byte [stage], 6
    xor esi, esi
    lea rdi, [io_version]
.next:
    mov eax, esi
    shl eax, 12
    add eax, 0xfec0001b
    call map_page
    ; Registro directo IOREGSEL. Restaurar el selector antes de decidir.
    mov edx, [rbx]
    mov dword [rbx], 0
    mov ecx, [rbx+16]
    mov dword [rbx], 1
    mov eax, [rbx+16]
    mov [rbx], edx
    cmp [rbx], edx
    jne leave_map
    shr ecx, 24
    and ecx, 15
    cmp byte [profile], 0
    je .id
    sub ecx, 13
.id:
    cmp ecx, esi
    jne leave_map
    shr eax, 16
    movzx eax, al
    cmp eax, 119
    ja leave_map
    mov [rdi+rsi*4], eax
    inc esi
    cmp esi, [profile]
    jbe .next
    cmp dword [io_version], 23
    jne leave_map
    mov byte [stage], 7
    xor r15d, r15d
    lea r14, [branch_a]
    jmp branch
