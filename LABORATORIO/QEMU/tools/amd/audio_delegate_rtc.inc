; Reloj virtual FIXTURE: alarma unica mediante MC146818 IRQ8.
section .text.rtc progbits alloc exec nowrite align=1
rtc_arm:
    call rtc_disable
    ; Leer segundos fuera de UIP y repetir si cambia la muestra.
    mov ecx, 0x100000
.sample:
    mov al, 0x8a
    out 0x70, al
    in al, 0x71
    test al, 0x80
    jnz .retry
    mov al, 0x80
    out 0x70, al
    in al, 0x71
    mov ah, al
    in al, 0x71
    cmp al, ah
    je .sampled
.retry:
    loop .sample
    jmp fail
.sampled:
    movzx esi, al
    mov al, 0x8b
    out 0x70, al
    in al, 0x71
    mov r10b, al
    test al, 4
    jnz .binary
    mov eax, esi
    and eax, 15
    cmp eax, 9
    ja fail
    shr esi, 4
    imul esi, 10
    add esi, eax
.binary:
    cmp esi, 59
    ja fail
    add esi, 3
    cmp esi, 60
    jb .bounded
    sub esi, 60
.bounded:
    mov eax, esi
    test r10b, 4
    jnz .alarm_sec
    xor edx, edx
    mov ecx, 10
    div ecx
    shl eax, 4
    or eax, edx
.alarm_sec:
    mov ah, al
    mov al, 0x81
    out 0x70, al
    mov al, ah
    out 0x71, al
    ; Alarma por segundos, sin filtro de minuto u hora.
    mov al, 0x83
    out 0x70, al
    mov al, 0xc0
    out 0x71, al
    mov al, 0x85
    out 0x70, al
    mov al, 0xc0
    out 0x71, al
    mov al, 0x8c
    out 0x70, al
    in al, 0x71
    mov al, 0x8b
    out 0x70, al
    mov al, r10b
    or al, 0x20
    out 0x71, al
    ret

rtc_disable:
    mov al, 0x8b
    out 0x70, al
    in al, 0x71
    and al, 0x8f ; Sin PIE, AIE ni UIE.
    out 0x71, al
    mov al, 0x8c
    out 0x70, al
    in al, 0x71
    ret

irq_rtc:
    mov al, 0x8c
    out 0x70, al
    in al, 0x71
    mov [r14+40], al
    and al, 0xa0
    cmp al, 0xa0 ; La causa habilitada debe ser AF. UF puede quedar pendiente.
    jne fail
    call rtc_disable
    inc dword [r14+32]
    mov al, 0xff
    out 0xa1, al
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    iretq
