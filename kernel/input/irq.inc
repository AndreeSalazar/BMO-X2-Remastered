; INTx via PIC ExtINT. Un reloj independiente sigue activo al dormir.
sleep_input:
    mov qword [driver_budget], 0
    mov byte [reason], 0
    cmp byte [silent], 0
    jne .nap
    mov al, [irq_bit]
    not al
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
    mov byte [credits], 64
    cmp byte [waiting], 1
    jne success
    mov rax, [abs HPET+0xf0]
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
    mov al, 0x0b
    out 0xa0, al
    in al, 0xa0
    cmp al, [irq_bit]
    jne domain_stop
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    inc qword [irq_count]
    mov byte [reason], 1
    and qword [rsp+16], ~512
    iretq

; CPL3 o reposo exacto de CPL0. IST3. Solo RAX temporal, 48 B antes de relevo.
watch_irq:
    cmp dword [abs APIC+0x110], 0x10000
    jne domain_stop
    mov dword [abs HPET+0x140], 0
    push rax
    mov rax, [abs HPET+0xf0]
    cmp rax, [watch_due]
    jb domain_stop
    cmp byte [calibrating], 0
    je .service
    cmp rsp, H+4*PAGE-1024-48
    jne domain_stop
    cmp qword [rsp+16], 8
    jne domain_stop
    cmp qword [rsp+32], H+4*PAGE
    jne domain_stop
    cmp qword [rsp+8], sample_resume
    jne domain_stop
    and qword [rsp+24], ~512
    jmp clock_ack
.service:
    add rax, 4*QUANTUM
    jc domain_stop
    mov [watch_due], rax
    mov [abs HPET+0x148], rax
    mov dword [abs HPET+0x140], 0x4004
    cmp [abs HPET+0xf0], rax
    jae domain_stop
    sub rax, 4*QUANTUM
    sub rax, [last_tick]
    cmp rax, 2*QUANTUM
    jb clock_ack
    inc qword [rescues]
    jmp clock_tick
timer_irq:
    cmp dword [abs APIC+0x110], 0x20000
    jne domain_stop
    cmp byte [calibrating], 0
    jne clock_open.fail
    push rax
    inc qword [slices]
clock_tick:
    cmp rsp, H+4*PAGE-1024-48
    jne domain_stop
    test word [rsp+24], 512
    jz domain_stop
    mov rax, [abs HPET+0xf0]
    mov [last_tick], rax
    inc qword [ticks]
    jz domain_stop
    cmp qword [rsp+16], 0x23
    je .user
    cmp qword [rsp+16], 8
    jne domain_stop
    cmp qword [rsp+32], H+4*PAGE-128
    jne domain_stop
    cmp qword [rsp+8], device_resume
    jne domain_stop
    mov byte [reason], 2
    and qword [rsp+24], ~512
    jmp clock_ack
.user:
    mov dword [abs APIC+0xb0], 0
    pop rax
    jmp schedule
clock_ack:
    mov dword [abs APIC+0xb0], 0
    pop rax
    iretq
ghost_apic:
    inc qword [spurious]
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
