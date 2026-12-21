; Sin pila, IF=DF=0. No se programa AMD-Vi. El resultado solo indica
; que las ocho tablas privadas existen y cada DTE es de denegacion.
prepare_b:
    cmp dword [seen_mask], 0x11b
    jne leave_map
    cmp dword [r14-16+MEMBERS], 5
    jne leave_map
    ; R14 apunta al final del ultimo resumen de rama. El grupo se mide
    ; por totales y mascaras. Rechazar un recuento incoherente.
    mov eax, [bme_mask]
    mov edx, [gap_mask]
    xor esi, esi
    xor edi, edi
    mov ecx, 9
.count:
    shr eax, 1
    adc esi, 0
    shr edx, 1
    adc edi, 0
    loop .count
    mov eax, [profile]
    lea rdx, [master]
    cmp esi, [rdx+rax*4]
    jne leave_map
    cmp edi, [r14-16+ACS_GAPS]
    jne leave_map
    lea rsi, [segment_pages]
    lea rdi, [segment_pa]
    mov rax, [image_pa]
    add rax, 9*PAGE
    mov ecx, 8
    xor ebp, ebp
.segment:
    movzx edx, byte [rsi]
    test edx, edx
    jz leave_map
    cmp edx, 64
    ja leave_map
    add ebp, edx
    cmp ebp, 36
    ja leave_map
    stosq
    shl edx, 12
    add rax, rdx
    inc rsi
    loop .segment
    cmp ebp, 36
    jne leave_map
    ; El ultimo byte pertenece al marco 44. El codigo auxiliar empieza en 45.
    mov rdx, [image_pa]
    add rdx, 45*PAGE
    cmp rax, rdx
    jne leave_map
    lea rdi, [dte_pool]
    xor eax, eax
    mov ecx, 36*PAGE/8
    rep stosq
    lea rdi, [dte_pool]
    mov ecx, 36*PAGE/32
.deny:
    mov byte [rdi], 1
    add rdi, 32
    loop .deny
    lea rsi, [dte_pool]
    mov ecx, 36*PAGE/32
.check:
    cmp qword [rsi], 1
    jne leave_map
    mov rax, [rsi+8]
    or rax, [rsi+16]
    or rax, [rsi+24]
    jnz leave_map
    add rsi, 32
    loop .check
    ; Reconstruir los cinco indices de USB B, aun en el ensayo Q35.
    ; Registrar desplazamientos relativos, nunca punteros para CPL3.
    lea rsi, [target_rids]
    lea rdi, [target_offsets]
    lea r8, [segment_pa]
    lea r9, [segment_pages]
    mov ecx, 5
.target:
    movzx eax, word [rsi]
    add rsi, 2
    mov edx, eax
    shr edx, 13
    and eax, 8191
    shl eax, 5
    movzx ebx, byte [r9+rdx]
    shl ebx, 12
    cmp eax, ebx
    jae leave_map
    add rax, [r8+rdx*8]
    sub rax, [r8]
    cmp rax, 36*PAGE-32
    ja leave_map
    stosd
    loop .target
    mov [table_pages], ebp
    mov dword [denied_count], 36*PAGE/32
%ifdef SEGMENT14
    %include "usb_b/segment14.inc"
%else
    mov byte [stage], 9
    jmp leave_map
%endif
