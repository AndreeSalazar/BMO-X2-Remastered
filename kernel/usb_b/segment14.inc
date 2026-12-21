; Fase 8 tras preparar DTE privadas. Reutilizar filas solo al terminar
; el inventario. Sin publicar tablas ni escribir PCI o AMD-Vi.
segment14:
    mov byte [stage], 8
    lea rbx, [root+(FRAMES-5)*PAGE]
    mov eax, [unit]
    call map_read
    mov rax, [rbx+0x30]
    mov rdx, [rbx+0x18]
.efr:
    cmp rax, [live_efr]
    jne leave_map
.ctrl:
    cmp rdx, [control]
    jne leave_map
    shr rax, 38
    and eax, 3
    mov ecx, eax
    mov esi, 1
    shl esi, cl
    mov [io_version], esi
    mov eax, edx
    and eax, 1
    mov [limits], eax
    shr rdx, 34
    and edx, 7
    mov ecx, edx
    mov edi, 1
    shl edi, cl
    mov [io_version+4], edi
    mov dword [limits+4], 0
    mov qword [routes+8], 0
.valid:
    cmp edi, esi
    ja leave_map
    ; Solo registros de los segmentos configurados. No desreferenciar
    ; las bases ni revelar direcciones del firmware en el panel.
    xor ecx, ecx
    mov rax, rbx
.base:
    mov rdx, [rax]
.again:
    cmp rdx, [rax]
    jne leave_map
    shr rdx, 12
    jz .next
    bts dword [limits+4], ecx
.next:
    lea rax, [rbx+rcx*8+0x100]
    inc ecx
    cmp ecx, edi
    jb .base
    ; Comprobar de nuevo el puente y las 256 funciones del bus.
    mov r13d, 40
    mov r12d, 0x100
    mov r10d, 0xc1b36
    cmp dword [profile], 0
    je .port
    mov r13d, 65
    mov r12d, 0x2b00
    mov r10d, 0x14841022
.port:
    mov edi, 8
    lea rsi, [commands]
    lea rbp, [models]
.read:
    mov eax, r13d
    shl eax, 12
    add eax, [ecam]
    call map_read
    mov edx, [rbx]
    cmp r13d, r12d
    jb .match
    cmp edi, 4
    ja .absent
    cmp edi, 2
    je .absent
    mov r10d, [rbp+rdi*4]
    cmp dword [profile], 0
    jne .match
    mov r10d, 0x51b36
    cmp edi, 3
    jne .match
    mov r10d, 0xd1b36
.match:
    cmp edx, r10d
    jne leave_map
    cmp edi, 8
    jne .perm
    mov eax, [rbx+0x18]
    and eax, 0xffffff
    cmp eax, 0x010100
    je .qwindow
    cmp eax, 0x2b2b00
    jne leave_map
    cmp dword [profile], 1
    jne leave_map
    jmp .perm
.qwindow:
    cmp dword [profile], 0
    jne leave_map
.perm:
    mov ax, [rbx+4]
.command:
    cmp ax, [rsi+rdi*2]
    jne leave_map
    bts dword [routes+8], edi
    test al, 3
    jz .advance
    bts dword [routes+12], edi
    jmp .advance
.absent:
    cmp dx, 0xffff
    jne leave_map
.advance:
    cmp r13d, r12d
    jae .child
    mov r13d, r12d
    xor edi, edi
    jmp .read
.child:
    inc r13d
    inc edi
    cmp edi, 256
    jb .read
    cmp dword [routes+8], 0x11b
    jne leave_map
    mov byte [stage], 9
    jmp leave_map
