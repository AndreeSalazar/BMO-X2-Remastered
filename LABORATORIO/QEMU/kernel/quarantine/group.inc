; Laboratorio Q35 marcado. IF=DF=0, RBX ventana UC. Sin CPL3 ni DMA.
; R12D vuelta, R13D RID, R14D mascara, EDI bit. RAX y flags volatiles.
; Solo map_page usa 8 B de pila. No hay entrega, ni siquiera tras exito.
quarantine:
    cmp dword [profile], 0
    jne .deny
    cmp qword [control], 0
    jne .deny
    cmp dword [seen_mask], 0x11b
    jne .deny
    cmp dword [branch_a+MEMBERS], 5
    jne .deny
    cmp dword [branch_a+USB_RID], 0x103
    jne .deny
    cmp dword [windows], 0x101
    jne .deny
    cmp dword [limits], 1
    jne .deny
    cmp dword [irq_flags], 8
    jne .deny
    cmp qword [routes], 0x10000
    jne .deny
    ; Solo los tres pci-testdev sin capacidad PCIe. Nunca extrapolar.
    cmp dword [unknown_mask], 0x13
    jne .deny
.pending:
    cmp dword [pending_mask], 0
    jne .deny
    cmp dword [bme_mask], 0x11b
    jne .deny
.budget:
    cmp dword [reset_count], 0
    jne .deny
    xor r12d, r12d
    jmp .scan
.deny:
    jmp leave_map

; Cotejar de nuevo los 256 RID tras cada transicion. Solo dos vueltas
; permiten retirar permisos, sin aceptar identidad ni topologia nuevas.
.scan:
    xor r14d, r14d
    mov r13d, 40
.next:
    mov eax, r13d
    shl eax, 12
    add eax, 0xe0000000
    call map_read
    mov eax, [rbx]
    cmp r13d, 40
    jne .child
    cmp eax, 0x000c1b36
    jne .deny
    cmp dword [rbx+0x18], 0x10100
    jne .deny
    cmp word [rbx+0x3e], 0
    jne .deny
    cmp byte [rbx+0x34], 0x54
    jne .deny
    cmp word [rbx+0x54], 0x4810
    jne .deny
    test byte [rbx+0x5e], 0x20
    jnz .deny
    test byte [rbx+0x4b], 0x80
    jnz .deny
    mov edi, 8
    jmp .command
.child:
    cmp ax, 0xffff
    je .advance
    movzx edi, r13b
    cmp edi, 4
    ja .fail
    cmp edi, 2
    je .fail
    cmp edi, 3
    je .usb
    cmp eax, 0x00051b36
    jne .fail
    cmp dword [rbx+8], 0xff0000
    jne .fail
    test word [rbx+6], 16
    jnz .fail
    jmp .command
.usb:
    cmp eax, 0x000d1b36
    jne .fail
    cmp dword [rbx+8], 0x0c033001
    jne .fail
    test word [rbx+6], 16
    jz .fail
    cmp byte [rbx+0x34], 0xa0
    jne .fail
.identity:
    cmp word [rbx+0xa0], 0x10
    jne .fail
    test byte [rbx+0xaa], 0x20
    jnz .fail
    ; Un reset debe haber retirado la direccion de BAR0, incluso si
    ; el comando ya parece cerrado. QEMU deja el indicador de 64 bits.
    cmp r12d, 3
    jb .command
.bar:
    cmp qword [rbx+0x10], 4
    jne .fail
.command:
    mov ax, [rbx+4]
    test r12d, r12d
    jz .inherited
    test r12b, 1
    jz .locked
    cmp r12d, 1
    jne .after
    cmp ax, 7
    jne .fail
    jmp .close
.after:
    ; El puente sigue cerrado. Los hijos vuelven con Command limpio.
    cmp edi, 8
    je .locked
    test ax, ax
    jnz .fail
.close:
    ; Reabrir RW solo para una funcion identificada. Nunca escribir Status.
    mov eax, r13d
    shl eax, 12
    add eax, 0xe000001b
    call map_page
    mov word [rbx+4], 0x400
    mov ax, [rbx+4]
.locked:
    cmp ax, 0x400
    jne .fail
    jmp .mark
.inherited:
    cmp ax, 7
    jne .fail
.mark:
    bts r14d, edi
.advance:
    cmp r13d, 40
    jne .step
    mov r13d, 255
.step:
    inc r13d
    cmp r13d, 512
    jb .next
    cmp r14d, 0x11b
    je recover_group
.fail:
    jmp leave_map
