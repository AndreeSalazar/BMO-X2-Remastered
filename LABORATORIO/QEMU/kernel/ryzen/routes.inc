; Tres registros IVHD de 8 B. Buscar por clase e ID, nunca por posicion.
; R11 conserva pages. RDI entrega los tres RID en orden MADT, HPET.
route_scan:
    mov al, 'I'
    lea rdi, [sources]
    lea rsi, [ids]
    mov dl, [rsi]
    cmp dl, [rsi+1]
    je stop
    xor ecx, ecx
.source:
    mov dl, 1
    cmp ecx, 2
    jb .io
    inc dl
.io:
    lea rbx, [special]
    xor r8d, r8d
    mov r9d, 3
.lookup:
    cmp word [rbx], 0x48
    jne stop
    cmp byte [rbx+2], 0
    jne stop
    cmp [rbx+SPECIAL_TYPE], dl
    jne .next
    mov dh, [rsi+rcx]
    cmp [rbx+SPECIAL_ID], dh
    jne .next
    inc r8d
    movzx r10d, word [rbx+SPECIAL_RID]
.next:
    add rbx, 8
    dec r9d
    jnz .lookup
    cmp r8d, 1
    jne stop
    ; El ensayo solo acepta las fuentes verificadas en ambas IVHD del Ryzen.
    ; IOAPIC 13 y HPET comparten RID 160. IOAPIC 14 usa RID 1.
    mov edx, 160
    cmp ecx, 1
    jne .match
    mov dl, 1
.match:
    cmp r10d, edx
    jne stop
    mov [rdi+rcx*2], r10w
    inc ecx
    cmp ecx, 3
    jb .source
    ; Ocho candidatos de _PRT en orden A-D por rama. El indice es relativo
    ; a la base MADT del segundo IOAPIC. No prueba MaxRedirEntry ni el pin.
    lea rdi, [pins]
    lea rsi, [gsi]
    xor ecx, ecx
    xor r8d, r8d
.pin:
    mov dl, [rsi+rcx]
    sub dl, [gsi_base]
    cmp dl, 16
    jae stop
    movzx edx, dl
    bts r8d, edx
    jc stop
    mov [rdi+rcx], dl
    inc ecx
    cmp ecx, 8
    jb .pin
    ; Pasar a prepare_tables sin entregar una IRQ.
