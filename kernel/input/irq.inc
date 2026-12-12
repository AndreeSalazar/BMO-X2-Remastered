; PIT Q35 a unos 18 Hz. Solo IRQ10 durante WAIT. IF=0 entre chequeo y STI.
sleep_input:
    mov qword [budget], 0
    mov byte [reason], 0
    cmp byte [silent], 0
    jne .nap
    mov al, 0xfb
    out 0xa1, al
.nap:
    sti
    hlt
device_resume:
    cli
    mov al, 0xff
    out 0xa1, al
    cmp byte [reason], 0
    je sleep_input
    cmp byte [waiting], 1
    jne success
    mov rax, [ticks]
    cmp rax, [due]
    jb success
    jmp to_reader

device_irq:
    cmp rsp, H+4*PAGE-1024-40
    jne domain_stop
    cmp qword [rsp+24], H+4*PAGE-128
    jne domain_stop
    test word [rsp+16], 512
    jz domain_stop
    lea rax, [device_resume]
    cmp [rsp], rax
    jne domain_stop
    cmp qword [rsp+8], 8
    jne domain_stop
    mov al, 0xff
    out 0xa1, al
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    inc qword [irq_count]
    mov byte [reason], 1
    and qword [rsp+16], ~512
    iretq

timer_irq:
    cmp rsp, H+4*PAGE-1024-40
    jne domain_stop
    test word [rsp+16], 512
    jz domain_stop
    push rax
    mov al, 0x20
    out 0x20, al
    inc qword [ticks]
    jz domain_stop
    cmp qword [rsp+16], 0x23
    je .user
    cmp qword [rsp+16], 8
    jne domain_stop
    lea rax, [device_resume]
    cmp [rsp+8], rax
    jne domain_stop
    mov byte [reason], 2
    and qword [rsp+24], ~512
    jmp .done
.user:
    cmp qword [rsp+40], 0x1b
    jne domain_stop
    inc qword [budget]
    cmp byte [owner], 2
    jne .driver
    cmp qword [budget], 2
    jb .done
    jmp .expired
.driver:
    cmp qword [budget], 64
    jb .done
.expired:
    cld
    inc qword [expired]
    jmp domain_fault
.done:
    pop rax
    iretq

; Si se enmascara IRQ10 con cascada pendiente, el PIC puede entregar
; el vector espurio 47. Consultar ISR. Solo el maestro recibio la cascada.
ghost_slave:
    push rax
    mov al, 0x0b
    out 0xa0, al
    in al, 0xa0
    test al, 0x80
    jnz domain_stop
    mov al, 0x62
    out 0x20, al
    jmp ghost_done
ghost_master:
    push rax
    mov al, 0x0b
    out 0x20, al
    in al, 0x20
    test al, 0x80
    jnz domain_stop
ghost_done:
    inc qword [spurious]
    jz domain_stop
    pop rax
    iretq
