; Mismos registros que quarantine. Sin anidar, map_page usa 8 B.
; Solo QEMU con cinco miembros sinteticos. El modelo de puente genera
; un reset sincrono en el flanco ascendente. No hay plazos de silicio.
recover_group:
    mov byte [stage], 8
    cmp r12d, 4
    je .finish
    cmp r12d, 2
    jne .again
    ; Tras el segundo cotejo sin permisos. Presupuesto de un solo pulso.
    cmp dword [reset_count], 0
    jne .fail
    mov eax, 0xe002801b
    call map_page
    cmp dword [rbx], 0x000c1b36
    jne .fail
    cmp word [rbx+4], 0x400
    jne .fail
    cmp dword [rbx+0x18], 0x10100
    jne .fail
    cmp word [rbx+0x3e], 0
    jne .fail
    inc dword [reset_count]
.assert_reset:
    mov word [rbx+0x3e], 0x40
    mov ax, [rbx+0x3e]
    mov word [rbx+0x3e], 0
    cmp word [rbx+0x3e], 0
    jne .fail
.receipt:
    cmp ax, 0x40
    jne .fail
.again:
    inc r12d
    jmp quarantine.scan
.finish:
    cmp dword [reset_count], 1
    jne .fail
    mov [sealed_mask], r14d
    mov byte [stage], 9
.fail:
    jmp leave_map
