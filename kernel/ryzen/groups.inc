; Sin prueba de ACS se conserva toda la rama. RCX limita cada indice.
; RBP base fisica, RBX filas, RDI indices de raiz, RSI las dos raices USB.
group_scan:
    lea rbx, [rows]
    lea rdi, [roots]
    lea rsi, [usb_roots]
    lea r11, [pages]
    xor ecx, ecx
    xor r8d, r8d
.next:
    mov al, 'G'
    movzx edx, word [rbx+rcx*8]
    test ecx, ecx
    jz .first
    cmp dx, [rbx+rcx*8-8]
    jbe stop
.first:
    ; Perfil de captura. Rechazar buses fuera de MCFG y el destino de alias.
    cmp edx, 0x8000
    jae stop
    cmp edx, 0xa5
    je stop
    movzx r9d, byte [rbx+rcx*8+SLOT_PARENT]
    test dh, dh
    jnz .child
    cmp r9b, 255
    jne stop
    mov r9d, ecx
    jmp .save
.child:
    cmp r9d, ecx
    jae stop
    cmp byte [rbx+r9*8+SLOT_KIND], 1
    jne stop
    movzx r9d, byte [rdi+r9]
.save:
    mov [rdi+rcx], r9b
    ; Una pagina por 128 RID, 64 paginas por segmento.
    mov r10d, edx
    shr r10d, 13
    shr edx, 7
    and edx, 63
    inc edx
    cmp [r11+r10], dl
    jae .kind
    mov [r11+r10], dl
.kind:
    cmp byte [rbx+rcx*8+SLOT_KIND], 2
    jb .advance
    ja stop
    cmp r8d, 2
    jae stop
    cmp r9d, ecx
    je stop
    mov [rsi+r8], r9b
    inc r8d
    mov al, 'I'
    cmp byte [rbx+rcx*8+SLOT_IRQ], 7
    jne stop
    mov dl, [rbx+rcx*8+SLOT_USED]
    test dl, dl
    jz stop
    cmp dl, [rbx+rcx*8+SLOT_MAX]
    ja stop
.advance:
    inc ecx
    cmp ecx, COUNT
    jb .next
    mov al, 'G'
    cmp r8d, 2
    jne stop
    mov dl, [rsi]
    cmp dl, [rsi+1]
    je stop
    ; Una mascara por puerto. Nunca convertirla en concesion.
    xor r9d, r9d
    xor r10d, r10d
.member:
    dec ecx
    mov dl, [rdi+rcx]
    cmp dl, [rsi]
    jne .other
    bts r9, rcx
.other:
    cmp dl, [rsi+1]
    jne .continue
    bts r10, rcx
.continue:
    test ecx, ecx
    jnz .member
    mov [masks], r9
    mov [masks+8], r10
    ; Caer en route_scan con ambos conjuntos completos.
