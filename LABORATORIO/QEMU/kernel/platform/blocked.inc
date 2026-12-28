; WAIT de A con B2 listo. BSP, IF=0, RSP=stack_top-64. La alarma ya corre.
; Los registros de A que no cubre la puerta ocupan 64 B mas. No se copia
; la pila de usuario. R15 de B2 es un bit reservado por esta sonda cerrada.
run_blocked:
    cmp qword [owner], 1
    jne fatal
    cmp byte [running], 0
    jne fatal
    cmp dword [switches], 2
    jb fatal
    push rbp
    push r8
    push r9
    push r10
    push r12
    push r13
    push r14
    push r15
    fxsave64 [peer_fx]
    mov rax, cr3
    lea rdx, [rax+12*PAGE+7]
    mov [client_pd+16], rdx
    mov cr3, rax
    mov byte [owner], 2
    mov byte [wait_state], WAIT_WORKER
    fxrstor64 [worker_fx]
    lea rbp, [frame_b]
    mov qword [rbp], 1
    jmp restore_task

; IST1 ya valido CPL3, lectura ausente, CR2=SNAP y propietario 2.
worker_page:
    cmp qword [rsp+8], 0x400926
    jne fatal
    test word [rsp+24], 512
    jz fatal
    mov byte [wait_fault], 14
    mov edx, 0x926
    jmp retire_worker

; IST3 ya valido el origen y la pila. B2 puede seguir sin cooperar.
worker_expiry:
    cmp qword [rsp+8], 0x23
    jne fatal
    cmp qword [rsp+32], 0x1b
    jne fatal
    cmp qword [rsp+24], 0x402ff0
    jne fatal
    test word [rsp+16], 512
    jz fatal
    test qword [rsp+16], ~0x10ad7
    jnz fatal
    mov rdx, [rsp]
    sub rdx, 0x400900
    mov rcx, 0x405201012201
    call check_resume
    add edx, 0x900

retire_worker:
    cmp qword [owner], 2
    jne fatal
    cmp dword [armed], 1
    jne fatal
    cmp qword [timer_grant+8], 0
    jne fatal
    mov [wait_ip], dx
    mov rax, cr3
    lea rdx, [rax+6*PAGE+7]
    mov [client_pd+16], rdx
    mov cr3, rax
    mov byte [owner], 1
    mov byte [wait_state], WAIT_IDLE
    fxrstor64 [peer_fx]
    lea rsp, [stack_top-128]
    pop r15
    pop r14
    pop r13
    pop r12
    pop r10
    pop r9
    pop r8
    pop rbp
    mov rbx, APIC
    cmp byte [wait_fault], 14
    jne .irq
    ; IST1 entro con SS nulo. Recuperar el selector de datos antes de dormir.
    mov ax, 0x10
    mov ss, ax
    jmp idle_local
.irq:
    ; La IRQ ya esta en servicio. Normalizar el marco IST3 para la ruta
    ; comun de EOI e IRETQ a CLI. El reloj PM decide si se cumplio el plazo.
    lea rsp, [stack_top-1024-40]
    mov qword [rsp], resumed
    mov qword [rsp+8], 8
    mov qword [rsp+16], 0x202
    mov qword [rsp+24], H+4*PAGE-64
    mov qword [rsp+32], 0x10
    jmp tick_frame.kernel
