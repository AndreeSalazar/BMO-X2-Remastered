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
%ifdef FENCE
    jmp quarantine
%elifdef USB_B
    jmp prepare_b
%else
    mov byte [stage], 9
    jmp leave_map
%endif
