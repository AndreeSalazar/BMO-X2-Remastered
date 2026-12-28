; R15 rama 0/1, R14 resumen de 16 B, R13 RID actual, RBX ventana UC.
; R12 indice de cola, R11 longitud, R10 cola de hasta ocho buses.
; R8 limite del padre. R9, RAX, RCX, RDX, RSI, RDI temporales.
; Una llamada como maximo. Se contabiliza todo hijo, incluso sin ACS.
%define MEMBERS 0
%define ACS_GAPS 4
%define USB_RID 8
%define PIN_GSI 12
%define CAP_ACS 0x0d
%define ACS_MASK 0x1d
branch:
    lea r10, [pending]
    xor r11d, r11d
    xor r12d, r12d
    mov r8d, 43
    mov r13d, 40
    cmp byte [profile], 0
    je .read
    mov r13d, 11
    test r15d, r15d
    jz .read
    mov r13d, 65
.read:
    mov eax, r13d
    shl eax, 12
    add eax, [ecam]
    call map_read
    mov edi, [rbx]
    cmp di, 0xffff
    je .absent
    test di, di
    jz leave_map
%ifdef USB_B
%ifndef FENCE
    ; Ningun RID visitado puede exceder su segmento de la reserva privada.
    mov eax, r13d
    shr eax, 13
    mov edx, r13d
    shr edx, 7
    and edx, 63
    lea rsi, [segment_pages]
    cmp dl, [rsi+rax]
    jae leave_map
%endif
%endif
    inc dword [r14+MEMBERS]
    lea rdx, [master]
    test word [rbx+4], 4
    jz .class
    inc dword [rdx+r15*4]
.class:
    mov esi, [rbx+8]
    shr esi, 8
    mov al, [rbx+14]
    and al, 0x7f
    test r12d, r12d
    jnz .child
    cmp esi, 0x060400
    jne leave_map
    mov edx, 0x000c1b36
    cmp byte [profile], 0
    je .model
    mov edx, r15d
    shl edx, 16
    add edx, 0x14831022
.model:
    cmp edi, edx
    jne leave_map
.child:
    cmp esi, 0x060400
    jne .endpoint
    cmp al, 1
    jne leave_map
    cmp r11d, 8
    jae leave_map
    mov edx, [rbx+0x18]
    mov eax, r13d
    shr eax, 8
    cmp dl, al
    jne leave_map
    shr edx, 8
    cmp dl, al
    jbe leave_map
    cmp dh, dl
    jb leave_map
    movzx eax, dh
    cmp eax, r8d
    ja leave_map
    ; Las ventanas hermanas deben ser disjuntas. Las anteriores pueden
    ; contener este intervalo solo si contienen al bus primario actual.
    xor ecx, ecx
.overlap:
    cmp ecx, r11d
    jae .enqueue
    mov ax, [r10+rcx*4]
    cmp dl, ah
    ja .pass
    cmp dh, al
    jb .pass
    mov esi, r13d
    shr esi, 8
    cmp sil, al
    jb leave_map
    movzx eax, ah
    cmp esi, eax
    ja leave_map
.pass:
    inc ecx
    jmp .overlap
.enqueue:
    mov [r10+r11*4], dx
    inc r11d
    test r12d, r12d
    jnz .acs
    lea rdi, [windows]
    mov [rdi+r15*4], dx
    test r15d, r15d
    jz .acs
    cmp dl, [windows+1]
    jbe leave_map
    jmp .acs
.endpoint:
    test al, al
    jnz leave_map
    cmp esi, 0x0c0330
    jne .acs
    cmp dword [r14+USB_RID], 0
    jne leave_map
    mov [r14+USB_RID], r13d
    ; Bits 0 y 1 MSI y MSI-X activos, 2 INTx deshabilitada,
    ; 3 bus maestro, 4 y 5 presencia de capacidad MSI y MSI-X.
    lea rsi, [irq_flags]
    lea rsi, [rsi+r15*4]
    test word [rbx+4], 0x400
    jz .bme
    or byte [rsi], 4
.bme:
    test word [rbx+4], 4
    jz .caps
    or byte [rsi], 8
.caps:
    test word [rbx+6], 16
    jz .pin
    movzx ecx, byte [rbx+0x34]
    mov r9d, 48
.next_cap:
    test ecx, ecx
    jz .pin
    test cl, 3
    jnz leave_map
    cmp cl, 0x40
    jb leave_map
    mov eax, [rbx+rcx]
    movzx ecx, ah
    cmp al, 5
    jne .msix
    or byte [rsi], 16
    bt eax, 16
    jnc .more
    or byte [rsi], 1
.msix:
    cmp al, 0x11
    jne .more
    or byte [rsi], 32
    bt eax, 31
    jnc .more
    or byte [rsi], 2
.more:
    dec r9d
    jnz .next_cap
    jmp leave_map
.pin:
    movzx eax, byte [rbx+0x3d]
    mov [r14+PIN_GSI], eax
    dec eax
    cmp eax, 3
    ja leave_map
    cmp byte [profile], 0
    jne .zen
    cmp edi, 0x000d1b36
    jne leave_map
%ifdef USB_B
    cmp r13d, 259
%else
    cmp r13d, 256
%endif
    jne leave_map
    movzx eax, byte [rbx+0x3c]
    cmp eax, 10
    jne leave_map
    jmp .record
.zen:
    mov ecx, 768
    mov edx, 0x43bc1022
    test r15d, r15d
    jz .usb
    mov ecx, 11011
    mov edx, 0x149c1022
.usb:
    cmp r13d, ecx
    jne leave_map
    cmp edi, edx
    jne leave_map
    ; Candidato de la DSDT de referencia. No escribir el RTE.
    lea rsi, [candidates]
    lea ecx, [rax+r15*4]
    movzx eax, byte [rsi+rcx]
    lea ecx, [rax-24]
    cmp ecx, [io_version+4]
    ja leave_map
.record:
    mov [r14+PIN_GSI+1], al
.acs:
    mov ecx, 0x100
    mov esi, 64
.cap:
    mov eax, [rbx+rcx]
    cmp eax, -1
    je .gap
    test eax, eax
    jz .gap
    cmp ax, CAP_ACS
    je .found
    shr eax, 20
    jz .gap
    test al, 3
    jnz leave_map
    cmp eax, 0x100
    jb leave_map
    mov ecx, eax
    dec esi
    jnz .cap
    jmp leave_map
.found:
    cmp ecx, 0xff8
    ja leave_map
    mov eax, [rbx+rcx+4]
    test r12d, r12d
    jnz .mask
    lea rdi, [acs_ports]
    mov [rdi+r15*4], eax
.mask:
    and eax, (ACS_MASK<<16)|ACS_MASK
    cmp eax, (ACS_MASK<<16)|ACS_MASK
    je .advance
.gap:
    inc dword [r14+ACS_GAPS]
%ifdef USB_B
    mov edx, 1
    jmp .record_b
%endif
.advance:
%ifdef USB_B
    xor edx, edx
.record_b:
    cmp r15d, [profile]
    jne .recorded
    call record_member
.recorded:
%endif
    test r12d, r12d
    jz .pop
    jmp .step
.absent:
    test r12d, r12d
    jz leave_map
.step:
    inc r13d
    test r13b, r13b
    jnz .read
.pop:
    cmp r12d, r11d
    jae .end
    movzx r13d, byte [r10+r12*4]
    shl r13d, 8
    movzx r8d, byte [r10+r12*4+1]
    inc r12d
    jmp .read
.end:
    lea rdi, [limits]
    mov [rdi+r15*4], r11d
    cmp dword [r14+USB_RID], 0
    je leave_map
    inc r15d
    add r14, 16
    cmp r15d, [profile]
    ja .done
    mov byte [stage], 8
    jmp branch
.done:
    ; La autoridad siempre queda vacia, incluso sin hermanos observados.
    jmp read_routes
