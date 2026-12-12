; Contrato cerrado de prueba. Un reinicio, dos generaciones, sin vuelta a cero.
; El cliente solo recibe la generacion inicial en su propia pila.
clear_client:
    mov qword [driver_budget], 0
    movzx eax, byte [generation]
    mov [abs 0x402008], eax
    mov dword [abs 0x402020], 2
    or word [rsp+16], 512
    fxrstor64 [driver_fx]
    ; Solo cascada del PIC para IRQ10. El PIT queda enmascarado.
zero_regs:
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
    xor esi, esi
    xor edi, edi
    xor ebp, ebp
    xor r8d, r8d
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
    xor r14d, r14d
    xor r15d, r15d
    iretq

; Retirada terminal para las otras excepciones de cliente, sin interpretar
; estado de un controlador que podria seguir activo.
client_error:
    add rsp, 8
client_fault:
    cld
    cmp qword [rsp+8], 0x23
    jne domain_stop
    mov al, 'G'
    out 0xe9, al
    jmp domain_fault

page_fault:
    cld
    mov rax, cr2
    mov [last_fault], rax
    cmp qword [rsp+16], 0x23
    jne domain_stop
    mov al, 'P'
    out 0xe9, al
    jmp domain_fault
driver_trap:
    cld
    cmp qword [rsp+8], 0x23
    jne domain_stop
    cmp byte [owner], 1
    je .driver
    cmp byte [closed], 0
    jne terminal
    jmp domain_fault
.driver:
    cmp qword [rsp], 0x403008
    jne domain_fault
    ; Solo recuperar si el transporte ya esta detenido.
    test dword [abs 0x406044], 1
    jz domain_fault
    cmp byte [waiting], 1
    jne domain_fault
    mov byte [closed], 1
    jmp domain_fault

channel_close:
    xor eax, eax
    mov [tx], rax
    mov [rx], rax
    mov [cancel_grant], rax
    mov [mail], rax
    mov [full], al
    lea rdi, [saved_pt]
    mov ecx, 6
    rep stosq
    cmp byte [closed], 1
    jne terminal
    cmp byte [generation], 1
    je .renew
    ; Sin tercera instancia. Despertar solo para cancelar y liberar entrada.
    mov byte [closed], 2
    jmp map_reader
.renew:
    ; El viejo WAIT recibe denegacion. Un token nuevo es necesario para rearmar.
    mov byte [generation], 2
    mov qword [rx], 0x20005
    jmp map_reader

restart:
    cmp byte [generation], 2
    jne domain_stop
    mov cr3, rax
    ; La pila retirada se limpia por completo solo con el bus desactivado.
    mov edi, 0x402000
    xor eax, eax
    mov ecx, 512
    rep stosq
    lea rdi, [driver_fx]
    mov ecx, 64
    rep stosq
    mov word [driver_fx], 0x37f
    mov dword [driver_fx+24], 0x1f80
    mov r13, cr3
    lea r14, [r13-5*PAGE]
    ; El primer marco DMA permanece en cuarentena. Hoja nueva, misma IOVA.
    lea rax, [r14+21*PAGE+1]
    bts rax, 61
    bts rax, 62
    mov [_start+14*PAGE+8], rax
    mov qword [_start+13*PAGE+8], 48
    cmp qword [_start+13*PAGE], 48
    jne domain_stop
    mov qword [domain_handle], 0x20003
    mov qword [tx], 0x20004
    mov qword [cancel_grant], 0x20006
    mov byte [closed], 0
    lea rsp, [stack_top]
    mov al, 'R'
    out 0xe9, al
    jmp device_setup
terminal:
    mov qword [rx], 0
    mov byte [waiting], 0
    lea rdi, [client_pt]
    xor eax, eax
    mov ecx, 9
    rep stosq
    mov rax, cr3
    mov cr3, rax
    mov byte [paused], 0
    mov dword [abs APIC+0x320], 0x10031
    mov dword [abs APIC+0x380], 0
    mov dword [abs HPET+0x140], 0
    mov al, 'Z'
    out 0xe9, al
    jmp domain_stop.halt
