; BSP IF=DF=0. R13=PML4, R14=base fisica. Conserva ambos y RSP.
; RAX, RDI, RDX y flags volatiles. En 11 tambien RCX. CALL usa 8 B. Solo texto, pila y BAR[0].
; La pila del lector conserva WAIT. No hay hoja de DMA ni bus master.
reset_only:
    cmp qword [_start+14*PAGE+8], 0
    jne domain_stop
    mov byte [closed], 3
    ; Ya sin bus master, tras recibo AMD-Vi y antes de conceder el reset.
    ; Q35 sin MSI ni MSI-X. Exigir PCIe en la primera capacidad.
.cap:
    mov edi, [pci_device]
%ifdef INPUT_PROBE11
    ; Volver a leer identidad, Command y cabecera antes del reset acotado.
.recheck:
    mov eax, edi
    call pci_read
    cmp eax, 0x000d1b36
    jne .blocked
    lea eax, [rdi+4]
    call pci_read
    cmp ax, 0x400
    jne .blocked
    lea eax, [rdi+12]
    call pci_read
    test eax, 0xff0000
    jnz .blocked
    mov ecx, edi
.sibling:
    add ecx, 256
    mov eax, ecx
    call pci_read
    cmp eax, -1
    jne .blocked
    mov eax, ecx
    and ah, 7
    cmp ah, 7
    jne .sibling
%endif
    lea eax, [rdi+0x34]
    call pci_read
    cmp al, 0xa0
    jne .blocked
    mov eax, edi
    mov al, 0xa0
    call pci_read
    cmp al, 0x10
    jne .blocked
    mov eax, edi
    mov al, 0xa8
    call pci_read
    ; Device Status bit 5. Un pendiente basta para cerrar sin reintento.
.pending:
    bt eax, 21
    jnc .ready
.blocked:
    mov al, 'T'
    out 0xe9, al
    jmp domain_fault
.ready:
    mov qword [domain_handle], 0x20007
    mov dword [abs 0x40200c], 0x20007
    lea rax, [r14+12*PAGE+5]
    mov [client_pt+3*8], rax
    add rax, 2*PAGE
    mov [client_pt+4*8], rax
    mov rax, [bar_pa]
    or al, 0x1f
    bts rax, 63
    mov [client_pt+6*8], rax
    cfg_select DEVICE+4
    mov ax, 0x402
    out dx, ax
    in ax, dx
    cmp ax, 0x402
    jne domain_fault
    mov al, 'Q'
    out 0xe9, al
    jmp reset_enter

; Desde pair_gate del driver, IF=DF=0, closed=3. Sin pila adicional.
; Entrada RAX/RDI/RSI/RDX. En error ABI conserva el marco de 128 B.
; Al confirmar el transporte se descarta ese marco, la pila y FX.
reset_gate:
    cmp rdi, 0x20007
    jne refuse
    cmp rdi, [domain_handle]
    jne refuse
    cmp rax, 1
    jne pair_gate.invalid
    cmp rsi, 3
    jne pair_gate.invalid
    test rdx, rdx
    jne pair_gate.invalid
    cmp byte [generation], 2
    jne domain_fault
    test dword [abs 0x406040], 3
    jnz domain_fault
    mov eax, [abs 0x406044]
    and eax, 0x801
    cmp eax, 1
    jne domain_fault
    cfg_select DEVICE+4
    in ax, dx
    cmp ax, 0x402
    jne domain_fault
    jmp clean_driver
