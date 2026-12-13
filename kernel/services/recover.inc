; IRQ en IST3 con IF=0. El presupuesto de tiempo sigue corriendo en SYSCALL.
; En retorno directo solo se altera RAX, salvado en la pila de interrupcion.
watch_irq:
    cmp dword [abs APIC+0x110], 0x10000
    jne domain_stop
    push rax
    mov dword [abs HPET+0x140], 0
    mov rax, [abs HPET+0xf0]
    cmp rax, [watch_due]
    jb domain_stop
    cmp byte [calibrating], 0
    je .rescue
    cmp rsp, H+4*PAGE-2048-48
    jne domain_stop
    cmp qword [rsp+16], 8
    jne domain_stop
    cmp qword [rsp+8], sample_resume
    jne domain_stop
    cmp qword [rsp+32], H+4*PAGE
    jne domain_stop
    and qword [rsp+24], ~512
    jmp ack
.rescue:
    add rax, 4*QUANTUM
    jc domain_stop
    mov [watch_due], rax
    mov [abs HPET+0x148], rax
    mov dword [abs HPET+0x140], 0x4004
    cmp [abs HPET+0xf0], rax
    jae domain_stop
    inc qword [rescues]
    jmp check_time
timer_irq:
    cmp dword [abs APIC+0x110], 0x20000
    jne domain_stop
    cmp byte [calibrating], 0
    jne clock_open.fail
    push rax
    inc qword [ticks]
check_time:
    cmp rsp, H+4*PAGE-2048-48
    jne domain_stop
    cmp qword [rsp+16], 0x23
    jne domain_stop
    cmp qword [rsp+40], 0x1b
    jne domain_stop
    test word [rsp+24], 512
    jz domain_stop
    mov rax, [abs HPET+0xf0]
    cmp rax, [session_end]
    jae .timeout
    cmp qword [owner], 0
    je ack
    cmp rax, [deadline]
    jb ack
    mov dword [abs APIC+0xb0], 0
    jmp overdue
.timeout:
    mov dword [abs APIC+0xb0], 0
    jmp session_fail
ack:
    mov dword [abs APIC+0xb0], 0
    pop rax
ghost_irq:
    iretq

; Solo se recupera un fallo de usuario. Desechar el marco, nunca saltar
; al RIP de un cliente perdido. R8 transmite el resultado al gestor.
service_page:
    cmp rsp, H+6*PAGE-48
    jne domain_stop
    test byte [rsp], 4
    jz domain_stop
    mov rax, cr2
    mov [fault_va], rax
    mov rdx, [rsp]
    mov [fault_code], rdx
    inc qword [page_faults]
    add rsp, 8
    jmp check_origin
service_error:
    add rsp, 8
service_fault:
    cmp rsp, H+4*PAGE-1536-40
    jne domain_stop
check_origin:
    cmp qword [rsp+8], 0x23
    jne domain_stop
    cmp qword [rsp+32], 0x1b
    jne domain_stop
invalid_frame:
    inc qword [faults]
    mov r8, -6
    jmp victim
overdue:
    inc qword [expired]
    mov r8, -5
victim:
    mov rbx, [owner]
    dec rbx
    cmp rbx, 1
    ja session_fail
    mov ecx, ebx
    shl ecx, 6
    lea rbp, [slots]
    add rbp, rcx

; RBP=slot, RBX=indice, IF=0. Invalidar antes de borrar y conservar
; solo la generacion. No reutilizar el marco de retorno del servicio.
release_slot:
    cld
    cmp qword [rbp+Slot.meta], META_CHANNEL
    jne domain_stop
    mov rax, [rbp+Slot.full]
    add [discarded], rax
    mov rdi, rbp
    xor eax, eax
    mov ecx, 7
    rep stosq
    lea rdi, [client_pt]
    mov ecx, 6
    rep stosq
    mov rdx, cr3
    mov cr3, rdx
    mov edi, ebx
    shl edi, 13
    add rdi, POOL
    mov ecx, 2*PAGE/8
    rep stosq
    mov ecx, ebx
    shl ecx, 9
    lea rdi, [rcx+FX+1024]
    mov ecx, 64
    rep stosq
.scrubbed:
    inc qword [dropped]
    xor r9d, r9d
    test r8, r8
    jnz restore_manager
    ; Retirada solicitada desde el gestor activo. Conservar su FX actual.
    fxsave64 [abs FX+512]
    jmp restore_manager

finish:
    cmp qword [slots+Slot.meta], 0
    jne busy
    cmp qword [slots+Slot_size+Slot.meta], 0
    jne busy
    mov r8b, 'Z'
    jmp shutdown
session_fail:
    mov r8b, 'X'
shutdown:
    cld
    mov dword [abs APIC+0x320], 0x10031
    mov dword [abs APIC+0x380], 0
    mov dword [abs HPET+0x140], 0
    xor eax, eax
    mov [domain_handle], rax
    mov [factory_meta], rax
    mov [owner], rax
    ; Si se pierde el gestor, contabilizar todas las bajas y descartes.
    mov rcx, [created]
    mov [dropped], rcx
    mov rcx, [slots+Slot.full]
    add rcx, [slots+Slot_size+Slot.full]
    add [discarded], rcx
    lea rdi, [slots]
    mov ecx, 2*Slot_size/8
    rep stosq
    lea rdi, [client_pt]
    mov ecx, 6
    rep stosq
    mov rdx, cr3
    mov cr3, rdx
    mov rdi, FX+512
    mov ecx, 3*512/8
    rep stosq
    mov rdi, POOL
    mov ecx, 4*PAGE/8
    rep stosq
    mov al, r8b
    out 0xe9, al
    jmp halt
domain_stop:
    mov al, '!'
    out 0xe9, al
halt:
    hlt
    jmp halt
