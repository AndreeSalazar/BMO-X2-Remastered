; Contrato cerrado de prueba. Un reinicio, dos generaciones, sin vuelta a cero.
; El cliente solo recibe la generacion inicial en su propia pila.
clear_client:
    mov byte [credits], 64
    mov qword [driver_budget], 0
    movzx eax, byte [generation]
    mov [abs 0x402008], eax
    mov dword [abs 0x402020], 2
    or word [rsp+16], 512
    fxrstor64 [driver_fx]
    ; Solo cascada del PIC para INTx. El PIT queda enmascarado.
zero_regs:
%ifdef INPUT_UNIFIED
    xor esi, esi
    xor edi, edi
worker_regs:
%endif
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
%ifndef INPUT_UNIFIED
    xor esi, esi
    xor edi, edi
%endif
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

; Clasificar solo marcos de cliente. Un fallo del BSP siempre detiene.
client_error:
    add rsp, 8
client_fault:
    cld
    cmp qword [rsp+8], 0x23
    jne bad_client_frame
    mov al, 'G'
    out 0xe9, al
    jmp client_loss

page_fault:
    cld
    mov rax, cr2
    mov [last_fault], rax
    cmp qword [rsp+16], 0x23
    jne bad_client_frame
    mov al, 'P'
    out 0xe9, al
    jmp client_loss
driver_trap:
    cld
    cmp qword [rsp+8], 0x23
    jne bad_client_frame
    cmp byte [owner], 1
    je .driver
%ifdef INPUT_UNIFIED
    cmp byte [owner], 3
    je service_fault
%endif
    cmp byte [closed], 0
    jne terminal
    jmp reader_loss
.driver:
    cmp qword [rsp], 0x403008
    jne client_loss
    cmp byte [closed], 0
    jne domain_fault
    test dword [abs 0x406044], 1
    jz client_loss
    jmp retire_driver
bad_client_frame:
    jmp domain_stop
client_loss:
%ifdef INPUT_UNIFIED
    cmp byte [owner], 3
    je service_fault
%endif
    cmp byte [owner], 1
    jne reader_loss
    cmp byte [closed], 0
    jne retire_driver.bad
    mov al, 'F'
    out 0xe9, al
retire_driver:
    ; El lector solo puede estar sin iniciar, en WAIT o suspendido.
    cmp byte [paused], 2
    je .resume
    cmp byte [paused], 0
    jne retire_driver.bad
    cmp byte [waiting], 1
    je .ready
    cmp qword [ticket], 0
    jne retire_driver.bad
    jmp .ready
.resume:
    cmp byte [waiting], 0
    jne retire_driver.bad
    inc qword [resumed]
.ready:
    mov byte [closed], 1
.bad:
    jmp domain_fault

channel_close:
%ifdef INPUT_PROBE16
    ; No volver al lector ni al driver. Vaciar canal y PT antes de esperar.
    jmp ledger_close
%elifdef INPUT_PROBE12
    jmp remote_close
%endif
%ifndef INPUT_PROBE16
    hot_base
%ifdef INPUT_UNIFIED
    ; Solo despues del retiro de DMA. No borrar la cuarentena.
    xor eax, eax
%ifdef INPUT_APPS
    mov [service_view], rax
    lea rdi, [service_slots]
    mov ecx, 9
.close:
    mov [rdi], al
    add rdi, 4
    loop .close
    mov rdi, POOL
    mov ecx, 18*PAGE/8
%else
    mov [service_slots+8], rax
    mov [service_slots+24], rax
    mov rdi, POOL
    mov ecx, 4*PAGE/8
%endif
    rep stosq
%endif
    jmp ledger_close
%endif
clear_channel:
    xor eax, eax
    ; Cuatro qwords consecutivos. El verificador fija orden y limite.
    lea rdi, [hot(tx)]
    mov ecx, 4
    rep stosq
    mov [hot(full)], al
    lea rdi, [saved_pt]
    mov ecx, 6
    rep stosq
%ifdef INPUT_PROBE16
    jmp terminal
restart:
dma_reopen:
    jmp domain_stop
%else
    cmp byte [hot(closed)], 4
    je rebuild_reader
    cmp byte [hot(owner)], 1
    jne terminal
    cmp byte [hot(closed)], 1
    jne terminal
    cmp byte [hot(generation)], 1
    je .renew
    ; Sin tercera instancia. Despertar solo para cancelar y liberar entrada.
    mov byte [hot(closed)], 2
    jmp map_reader
.renew:
    ; El viejo WAIT recibe denegacion. Un token nuevo es necesario para rearmar.
    mov byte [hot(generation)], 2
    mov qword [hot(rx)], 0x20005
    jmp map_reader

restart:
    cmp byte [hot(generation)], 2
    jne domain_stop
    cmp byte [hot(closed)], 1
    jne domain_stop
    mov cr3, rax
clean_driver:
    ; La pila retirada se limpia por completo solo con el bus desactivado.
    mov edi, 0x402000
    xor eax, eax
    mov ecx, 512
    rep stosq
    lea rdi, [driver_fx]
%ifdef INPUT_UNIFIED
    lea rsi, [blank_fx]
    mov cl, 64
    rep movsq
%else
    mov ecx, 64
    rep stosq
    mov word [driver_fx], 0x37f
    mov dword [driver_fx+24], 0x1f80
%endif
    mov r13, cr3
    lea r14, [r13-5*PAGE]
    cmp byte [closed], 1
    je reset_only
    cmp byte [closed], 3
    jne domain_stop
    ; El primer marco DMA permanece en cuarentena. Hoja nueva, misma IOVA.
    lea rax, [r14+(21+DTE_EXTRA)*PAGE+1]
    bts rax, 61
    bts rax, 62
    mov [_start+14*PAGE+8], rax
    mov eax, 96
    jmp submit_dma
dma_reopen:
    mov qword [domain_handle], 0x20003
    mov qword [tx], 0x20004
    mov qword [cancel_grant], 0x20006
    mov byte [closed], 0
    lea rsp, [stack_top]
    mov al, 'R'
    out 0xe9, al
    jmp device_setup
; R13=PML4, FX y pila limpios. Limitar el salto de CPL a la pagina critica.
reset_enter:
    mov cr3, r13
    lea rsp, [stack_top]
%ifdef INPUT_UNIFIED
    jmp driver_frame
%else
    push 0x1b
    push 0x402ff8
    push 2
    push 0x23
    push 0x403010
    jmp clear_client
%endif
%endif
terminal:
    mov qword [rx], 0
    cmp byte [waiting], 0
    je .empty
    inc qword [rx_abort]
    mov byte [waiting], 0
.empty:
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
%ifdef INPUT_PROBE16
    jmp remote_close
finish16:
%endif
    mov al, 'Z'
    out 0xe9, al
    jmp domain_stop.halt
