; Q35 virtual. BSP IF=DF=0. No conceder ni reiniciar la rama observada.
; R9..R14 y RSP preservados. Resto volatil. CALL pci_read usa 8 B.
; Mismo recorrido antes de la primera escritura y despues de los 12 acuses.
branch15:
    xor r8d, r8d
    jmp short scan15
reset_gate:
    jmp refuse
reset_only:
    cmp qword [_start+14*PAGE+8], 0
    jne domain_stop
    cmp dword [remote_done], 0x1fff
    jne domain_stop
    mov r8d, 1
scan15:
    cmp [branch_pass], r8d
    jne domain_stop
    mov ebx, 0x80003000
    lea rsi, [branch_records]
    mov edi, 8
    xor ebp, ebp
.read:
    mov eax, ebx
    call pci_read
    cmp ebx, 0x80003000
    je .port
    cmp edi, 4
    ja .absent
    cmp edi, 2
    je .absent
    mov ecx, 0x51b36
    cmp edi, 3
    jne .model
    mov ecx, 0xd1b36
.model:
    cmp eax, ecx
    jne .bad
    lea eax, [rbx+12]
    call pci_read
    test eax, 0x7f0000
    jnz .bad
    lea eax, [rbx+8]
    call pci_read
    shr eax, 8
    cmp edi, 3
    je .xhci
    cmp eax, 0xff00
    jne .bad
    jmp short .save
.xhci:
    cmp eax, 0x0c0330
    jne .bad
    lea eax, [rbx+16]
    call pci_read
    cmp eax, 0x81000004
    jne .bad
    lea eax, [rbx+20]
    call pci_read
    test eax, eax
    jne .bad
    jmp short .save
.bad:
    mov al, 'B'
    out 0xe9, al
    jmp domain_stop
.port:
    cmp eax, 0xc1b36
    jne .bad
    lea eax, [rbx+8]
    call pci_read
    shr eax, 8
    cmp eax, 0x060400
    jne .bad
    lea eax, [rbx+12]
    call pci_read
    and eax, 0x7f0000
    cmp eax, 0x10000
    jne .bad
    lea eax, [rbx+24]
    call pci_read
    and eax, 0xffffff
    cmp eax, 0x010100
    jne .bad
.save:
    bts ebp, edi
    lea eax, [rbx+0x3c]
    call pci_read
    shl eax, 16
    mov ecx, eax
    lea eax, [rbx+4]
    call pci_read
    cmp ax, -1
    je .bad
    mov cx, ax
    test r8d, r8d
    jnz .compare
    mov [rsi], ecx
.compare:
    cmp [rsi], ecx
    jne .bad
    add rsi, 4
    cmp edi, 8
    jne .advance
    mov ebx, 0x80010000
    xor edi, edi
    jmp .read
.absent:
    cmp eax, -1
    jne .bad
.advance:
    add ebx, 256
    inc edi
    cmp edi, 256
    jb .read
    cmp ebp, 0x11b
    jne .bad
    inc dword [branch_pass]
    test r8d, r8d
%ifdef INPUT_PROBE16
    jnz finish16
%else
    jnz terminal
%endif
    mov ebx, 0x80003000
    jmp find_usb.next
