; Antes de CR3. RAX=BAR, EBX=selector hijo, IF=DF=0. Sin anidar CALL.
; Destruye RAX/RCX/RDX/RDI y flags. R12D=RID de 16 bits sin truncar el bus.
bridge_route:
    ; BAR completo dentro de la apertura no prefetch del puerto.
    shr rax, 20
    mov edx, [bridge_window]
    mov ecx, edx
    shr edx, 20
    cmp rax, rdx
    ja .reject
    movzx ecx, cx
    shr ecx, 4
    cmp eax, ecx
    jb .reject
    mov r12d, ebx
    shr r12d, 8
    movzx r12d, r12w
    mov edi, [bridge_selector]
    lea eax, [rdi+4]
    call pci_read
    and al, 6
    cmp al, 6
    jne .reject
    lea eax, [rdi+0x3c]
    call pci_read
    cmp ah, 1
    jne .reject
    cmp al, [irq_line]
    jne .reject
    jmp check_ivrs
.reject:
    jmp find_usb.bad
