; RBX hueco temporal. Leer la entrada candidata sin armar ni enmascarar.
; El selector se repone incluso ante cambio de la parte baja. Sin STI.
read_routes:
    mov eax, [profile]
    shl eax, 12
    add eax, 0xfec0001b
    call map_page
    lea rsi, [branch_a+PIN_GSI+1]
    lea rdi, [routes]
    xor ebp, ebp
.next:
    movzx eax, byte [rsi]
    cmp byte [profile], 0
    je .index
    sub eax, 24
.index:
    mov ecx, [profile]
    lea rdx, [io_version]
.bound:
    cmp eax, [rdx+rcx*4]
    ja leave_map
    lea ecx, [rax*2+16]
    mov edx, [rbx]
    mov [rbx], ecx
    mov r8d, [rbx+16]
    inc ecx
    mov [rbx], ecx
    mov r9d, [rbx+16]
    dec ecx
    mov [rbx], ecx
    mov eax, [rbx+16]
    mov [rbx], edx
    cmp [rbx], edx
    jne leave_map
    cmp eax, r8d
    jne leave_map
    stosd
    mov eax, r9d
    stosd
    add rsi, 16
    inc ebp
    cmp ebp, [profile]
    jbe .next
%ifdef GSI18
    ; Ultima rama observada. Conservar la primera muestra en [rdi-8].
    ; Exigir identidad, pin e indice exactos antes de volver a abrir ECAM.
.recheck:
    mov eax, [rsi-21]
    movzx ebp, byte [rsi-17]
    cmp byte [profile], 0
    je .q35
    cmp eax, 0x2b03
    jne leave_map
    cmp dword [rsi-17], 0x2703
    jne leave_map
    mov r10d, 0x149c1022
    mov r11d, 0x2e
    jmp .device
.q35:
    cmp eax, 0x100
    jne leave_map
    cmp dword [rsi-17], 0x0a01
    jne leave_map
    mov r10d, 0x000d1b36
    mov r11d, 0x24
.device:
    cmp ecx, r11d
    jne leave_map
    shl eax, 12
    add eax, [ecam]
    call map_read
    cmp [rbx], r10d
    jne leave_map
.pin:
    cmp [rbx+0x3d], bpl
    jne leave_map
    mov eax, [profile]
    shl eax, 12
    add eax, 0xfec0001b
    call map_page
    ; Segunda lectura alta-baja-alta. Restaurar IOREGSEL antes de decidir.
    mov edx, [rbx]
    inc ecx
.select:
    mov [rbx], ecx
    mov r9d, [rbx+16]
    dec ecx
    mov [rbx], ecx
    mov r8d, [rbx+16]
    inc ecx
    mov [rbx], ecx
    mov eax, [rbx+16]
    mov [rbx], edx
    cmp [rbx], edx
    jne leave_map
    cmp eax, r9d
    jne leave_map
.high:
    cmp eax, [rdi-4]
    jne leave_map
.low:
    cmp r8d, [rdi-8]
    jne leave_map
    ; Mascara puesta y sin entrega en curso ni Remote IRR observados.
    and r8d, 0x15000
.masked:
    cmp r8d, 0x10000
    jne leave_map
%endif
%ifdef FENCE
    jmp quarantine
%elifdef USB_B
    jmp prepare_b
%else
    mov byte [stage], 9
    jmp leave_map
%endif
