; Q35, un BSP, dos PIC y PIT. Entradas con IF=0. Solo B corre con IF=1
; durante la espera de A. El TSC decide el plazo, PIT solo fuerza revision.
global timer_irq
section .text
arm_timer:
    mov [deadline_ticks], rsi
    mov al, 0xff
    out 0x21, al
    out 0xa1, al
    mov al, 0x11
    out 0x20, al
    out 0xa0, al
    mov al, 0x20
    out 0x21, al
    mov al, 0x28
    out 0xa1, al
    mov al, 4
    out 0x21, al
    mov al, 2
    out 0xa1, al
    mov al, 1
    out 0x21, al
    out 0xa1, al
    mov al, 0xff
    out 0xa1, al
    mov al, 0x34                     ; Canal 0, modo 2, divisor 11932.
    out 0x43, al
    mov al, 0x9c
    out 0x40, al
    mov al, 0x2e
    out 0x40, al
    mov al, 0xfe
    out 0x21, al
    push 0x1b
    push 0x402ff8
    push 0x202
    push 0x23
    cmp byte [spin_probe], 0
    jne .spin
    push 0x400000
    jmp clear_client
.spin:
    push 0x400210
    jmp select_sender

sender_frame:
    push 0x1b
    push r11
    push 0x202
    push 0x23
    push rcx
    jmp dispatch.resolve

; IST3 independiente dentro de la pagina BSP. Marco CPU de 40 bytes.
; Preservar registros en una IRQ temprana. La IRQ terminal retira a B.
timer_irq:
    cld
    push rax
    push rdx
    cmp qword [rsp + 24], 0x23
    jne stop_client
    cmp byte [client_index], 1
    jne stop_client
    cmp byte [peer_phase], 1
    jne stop_client
    mov rax, [rsp + 16]
    mov [irq_rip], rax
    mov rax, [irq_count]
    add rax, 1
    mov [irq_count], rax
    mov al, 0x20
    out 0x20, al
    read_ticks
    sub rax, [started]
    cmp rax, [deadline_ticks]
    jae .timeout
    pop rdx
    pop rax
    iretq
.timeout:
    mov [signal_ticks], rax
    mov al, 0xff
    out 0x21, al
    mov byte [peer_phase], 4
    mov byte [send_grant + Grant.rights], 0
    jmp return_receiver

finish_receiver:
    cmp byte [peer_phase], 4
    jne replace_client
    mov byte [receive_grant + Grant.rights], 0
    mov byte [local_grant + Grant.rights], 0
    jmp early_fault_stop.marker

section .irq_state progbits alloc write align=16
deadline_ticks: dq 0
irq_count: dq 0
irq_rip: dq 0
