; IF=0. R9 y R11 son puestos supervisores, solo 2 y 4. RAX,RCX,R11
; volatiles. Tras publicar o cancelar con LOCK, la IPI es solo un aviso.
; Si ICR esta ocupado el reloj ya armado rescata la espera. Pila 8 B.
notify_peer:
    test byte [r11+EVENT], 4
    jz .done
    mov ecx, [r9+TAG]
    xor ecx, 6
    shl ecx, 24
    mov r11, APIC
    bt dword [r11+0x300], 12
    jc .done
    mov [r11+0x310], ecx
.send:
    mov dword [r11+0x300], 50
    inc dword [r9+SENT]
.done:
    ret

; Solo desde WAIT registrado. RSP = STACK_PTR-8 guarda el R9 de usuario.
; IST3 valida ese RSP y vuelve sin IF. IPI y HPET temprano conservan
; el turno. Solo un reloj consumido exige rearme. Pila maxima 24 B.
wait_block:
    inc dword [r9+BLOCKS]
    sti
    hlt
wait_woke:
    cli
    cmp byte [r9+ARMED], 0
    jne wait_check
    push r10
    mov r10, APIC
    call arm_timer
    pop r10
    jmp wait_check
