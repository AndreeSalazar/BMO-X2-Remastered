; Solo Q35. BSP, IF=DF=0 antes de CR3. R9..R11, R13 y R14 intactos.
; Grupo exclusivo de un puerto 1b36:000c y una funcion 01:00.0.
; CF8/CFC, sin escritura de configuracion. Solo pci_read usa pila (8 B).
find_usb:
    mov ebx, 0x80000000
.scan:
    mov eax, ebx
    call pci_read
    cmp ax, 0xffff
    je .next
    mov edi, eax
    lea eax, [rbx+12]
    call pci_read
    shr eax, 16
    and al, 0x7f
    mov ebp, eax
    lea eax, [rbx+8]
    call pci_read
    shr eax, 8
    cmp ebx, 0x80010000
    jae .child
    test bpl, bpl
    jnz .port
    cmp eax, 0x0c0330
    je .bad
    cmp edi, 0x000d1b36
    je .bad
.next:
    add ebx, 256
    cmp ebx, 0x80020000
    jb .scan
    mov ebx, [pci_device]
    test ebx, ebx
    jnz .route
.bad:
    mov al, 'P'
    out 0xe9, al
    jmp domain_stop
.child:
    cmp ebx, 0x80010000
    jne .bad
    cmp dword [bridge_selector], 0
    je .bad
    test bpl, bpl
    jnz .bad
    cmp edi, 0x000d1b36
    jne .bad
    cmp eax, 0x0c0330
    jne .bad
    mov [pci_device], ebx
    jmp .next
.port:
    cmp bpl, 1
    jne .bad
    cmp edi, 0x000c1b36
    jne .bad
    cmp eax, 0x060400
    jne .bad
    cmp dword [bridge_selector], 0
    jne .bad
    mov [bridge_selector], ebx
    lea eax, [rbx+0x18]
    call pci_read
    and eax, 0xffffff
    cmp eax, 0x010100
    jne .bad
    lea eax, [rbx+0x20]
    call pci_read
    test eax, 0x000f000f
    jnz .bad
    mov [bridge_window], eax
    jmp .next
