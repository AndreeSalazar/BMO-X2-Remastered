; BSP IF=DF=0, sin pila. Perder al lector invalida la sesion completa.
; Solo tras haber armado WAIT y con la primera generacion aun abierta.
; No se admite un fallo del marco de retorno como solicitud de reinicio.
reader_loss:
    cmp byte [owner], 2
    jne domain_stop
    cmp byte [generation], 1
    jne domain_fault
    cmp byte [closed], 0
    jne domain_fault
    cmp byte [waiting], 0
    jne domain_fault
    cmp qword [ticket], 0
    je domain_fault
    mov byte [closed], 4
    jmp domain_fault

; Desde clear_channel tras aislar PCI, DMA y los dos extremos. Solo sigue
; mapeada la pila de usuario del lector en 0x402000 junto a su RX.
; RAX, RCX, RDI y flags volatiles. No importar estado del lector caido.
rebuild_reader:
    xor eax, eax
    mov [paused], al
    mov [reader_budget], rax
    mov edi, 0x402000
    mov ecx, 512
    rep stosq
    lea rdi, [reader_fx]
%ifdef INPUT_UNIFIED
    lea rsi, [blank_fx]
    mov cl, 64
    rep movsq
%else
    mov ecx, 64
    rep stosq
    mov word [reader_fx], 0x37f
    mov dword [reader_fx+24], 0x1f80
%endif
    mov byte [closed], 1
    mov byte [generation], 2
    mov qword [rx], 0x20005
    mov dword [abs 0x402008], 0x20005
    mov al, 'L'
    out 0xe9, al
    jmp reader_entry
