; 07. R9/R10 son los del inventario. La ventana queda cerrada por defecto.
check_window:
    mov rsi, [mcfg]
    test rsi, rsi
    jz .end
    cmp dword [rsi+4], 60
    jne .end
    add rsi, 36
    lea rdi, [board]
    mov ecx, 3
    repe cmpsq
    jne .end
    mov eax, [board+8]
    lea rcx, [rax+0x2c00000]
    xor edi, edi
.next:
    mov rsi, [r10+rdi*8]
    cmp [rsi], rcx
    jae .ok
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp rdx, rax
    jbe .advance
    cmp qword [rsi+16], 1
    jne .end
.advance:
    inc edi
    cmp rdi, r9
    jb .next
.ok:
    mov byte [window_ok], 1
.end:
    jmp survey

; Solo BSP. En 09 antes del prestamo, en 07/08 tras el ultimo acuse. R9 y R8 se conservan para el manejo de fallo.
; Ventana 13 en la PT de trabajo. RO, NX y PAT 3 UC. Nunca modificar PCI.
observe_b:
    cmp byte [window_ok], 1
    jne close_map
    mov eax, [origin]
    cmp eax, [board+24]
    jne close_map
    xor r10d, r10d
.pass:
    mov byte [reason], 0x71
    mov rbx, H+13*PAGE
    lea rbp, [models]
    mov r12d, [board+28]
    mov r13d, [board+32]
    shl r13d, 8
    mov edi, 8
.read:
    mov eax, r12d
    shl eax, 12
    add eax, [board+8]
    or eax, 0x19
    bts rax, 63
.map:
    mov [pt+13*8], rax
    invlpg [rbx]
    mov edx, [rbx]
    inc dword [scanned]
    cmp edx, -1
    je .next
    cmp dword [scanned], 1
    je .bridge
    cmp edi, 4
    ja .bad
    cmp edi, 2
    je .bad
    cmp edx, [rbp+rdi*4]
    jne .bad
    test byte [rbx+14], 0x7f
    jnz .bad
    cmp edi, 3
    jne .command
    mov eax, [rbx+8]
    shr eax, 8
    cmp eax, 0x0c0330
    jne .bad
%ifdef CPU_REVOKE
.save:
    mov r14, [pt+13*8]
    mov [gaps], r12d
    mov [port_acs], edx
%endif
    jmp .command
.bad:
    jmp close_map
.bridge:
    cmp edx, [rbp+20]
    jne .bad
    mov eax, [rbx+8]
    shr eax, 8
    cmp eax, 0x060400
    jne .bad
    mov al, [rbx+14]
    and al, 0x7f
    cmp al, 1
    jne .bad
    mov eax, [rbx+24]
    and eax, 0xffffff
    imul ecx, r13d, 257
    cmp eax, ecx
    jne .bad
.command:
    bts [members], edi
%ifdef CPU_REVOKE
    test word [rbx+4], 4
    jz .next
    bts [masters], edi
%elifdef CPU_OWNER
%ifdef CPU_ROUTE
    ; 17. Mitades altas de masters y unknown_mask para Pin:Line
    ; del xHCI y el puente. No deducir una ruta de la funcion PCI.
    mov ax, [rbx+0x3c]
    cmp ah, 4
    ja .bad
    cmp edi, 8
    jne .endpoint
    mov [unknown_mask+2], ax
.endpoint:
    cmp edi, 3
    jne .permissions
    mov [masters+2], ax
.permissions:
    mov eax, [rbx+4]
    cmp ax, -1
    je .unknown
    test al, 4
    jz .express
    bts [masters], edi
%else
    ; 08. BME bajo, IO o MEM en la mitad alta. Estado PCIe aparte.
    mov eax, [rbx+4]
    cmp ax, -1
    je .unknown
    test ah, 4
    jnz .master
    lea ecx, [rdi+16]
    bts [pending_mask], ecx
.master:
    test al, 4
    jz .decode
    bts [masters], edi
.decode:
    test al, 3
    jz .express
    lea ecx, [rdi+16]
    bts [masters], ecx
%endif
.express:
    bt eax, 20
    jnc .unknown
    movzx ecx, byte [rbx+0x34]
    mov esi, 48
.cap:
    cmp cl, 0x40
    jb .unknown
    test cl, 3
    jnz .unknown
    mov eax, [rbx+rcx]
    cmp al, 0x10
    je .status
    movzx ecx, ah
    dec esi
    jnz .cap
    jmp .unknown
.status:
    cmp cl, 0xf4
    ja .unknown
    mov ax, [rbx+rcx+10]
    cmp ax, -1
    je .unknown
.mask:
    test al, 0x20
%ifdef CPU_ROUTE
    jz .acs17
    bts [pending_mask], edi
.acs17:
    mov ecx, 0x100
    mov esi, 64
.ext17:
    mov eax, [rbx+rcx]
    cmp eax, -1
    je .gap17
    cmp ax, 13
    je .found17
    shr eax, 20
    test al, 3
    jnz .gap17
    cmp eax, 0x100
    jb .gap17
    mov ecx, eax
    dec esi
    jnz .ext17
    jmp .gap17
.found17:
    cmp ecx, 0xff8
    ja .gap17
    mov eax, [rbx+rcx+4]
    cmp eax, -1
    je .gap17
    and eax, 0x001d001d
    cmp eax, 0x001d001d
    je .next
    jmp .gap17
.unknown:
    bts [unknown_mask], edi
.gap17:
    lea ecx, [rdi+16]
    bts [pending_mask], ecx
%else
    jz .next
    bts [pending_mask], edi
    jmp .next
.unknown:
    bts [unknown_mask], edi
%endif
%else
    test word [rbx+4], 4
    jz .acs
    bts [masters], edi
.acs:
    mov ecx, 0x100
    mov esi, 64
.cap:
    mov eax, [rbx+rcx]
    cmp eax, -1
    je .gap
    cmp ax, 13
    je .found
    shr eax, 20
    jz .gap
    test al, 3
    jnz .bad
    cmp eax, 0x100
    jb .bad
    mov ecx, eax
    dec esi
    jnz .cap
    jmp .bad
.found:
    cmp ecx, 0xff8
    ja .bad
    mov eax, [rbx+rcx+4]
    cmp edi, 8
    jne .mask
    mov [port_acs], eax
.mask:
    cmp eax, -1
    je .gap
    and eax, 0x001d001d
    cmp eax, 0x001d001d
    je .next
.gap:
    bts [gaps], edi
%endif
.next:
    cmp dword [scanned], 1
    jne .advance
    cmp dword [members], 0x100
    jne .bad
    mov byte [reason], 0x72
    xor edi, edi
    jmp .child
.advance:
    inc edi
    cmp edi, 256
    je .done
.child:
    lea r12d, [r13+rdi]
    jmp .read
.done:
    cmp dword [members], 0x11b
    jne close_map
%ifdef CPU_REVOKE
.publish:
    mov qword [pt+13*8], 0
    invlpg [rbx]
    mov [pt+8*8], r14
    mov byte [reason], 0
    jmp open_local.identify
%else
    test r10d, r10d
    jnz .compare
    mov r11, [members]
    mov r14, [gaps]
    inc r10d
    xor eax, eax
    mov [members], rax
    mov [gaps], rax
    mov [scanned], eax
    jmp .pass
.compare:
    mov byte [reason], 0x73
    cmp r11, [members]
    jne close_map
    cmp r14, [gaps]
    jne close_map
    mov byte [reason], 0
    mov byte [stage], 9
    jmp close_map
%endif
