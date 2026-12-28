; Q35 directo. Nueve instancias, un solo turno y un prestamo visible.
; Entrada desde owner 2 con marco ya guardado. IF=DF=0. Sin punteros CPL3.
service_gate:
    cmp byte [hot(closed)], 0
    jne .no
    mov rcx, [rx]
    test rcx, rcx
    jz .no
    cmp dil, 9
    je scanline
    dec rax
    jne .no
    mov ebx, edi
    and ebx, 15
    cmp bl, 9
    jae .no
    lea rbp, [rbx*4+service_slots]
    cmp byte [rbp], 0
    jnz .live
    lea rcx, [rcx+rbx+43]
    cmp rdi, rcx
    jne .no
    dec rsi
    or rsi, rdx
    jnz .no
    cmp word [rbp+2], -1
    je .no
    inc word [rbp+2]
    add bl, 16
    mov [rbp], bl
    mov edx, [rbp]
    jmp return_pair
.no:
    jmp refuse
.live:
    mov ecx, [rbp]
    cmp rdi, rcx
    jne .no
    fxsave64 [reader_fx]
    dec rsi
    je .run
    dec rsi
    jne .no
    test rdx, rdx
    jnz .no
    xor r8d, r8d
    jmp service_drop
.run:
    mov [active_service], rbp
    mov byte [owner], 3
    mov rcx, [abs HPET+0xf0]
    add rcx, DEADLINE
    jc domain_stop
    mov [service_due], rcx
    mov rcx, cr3
    shl ebx, 13
    lea rax, [rcx+rbx+19*PAGE+5]
    bts rax, 63
    mov [service_view], rax
    add rax, 2
    mov [client_pt+32], rax
    sub rax, PAGE
    mov [client_pt+16], rax
    mov cr3, rcx
    fxrstor64 [blank_fx]
    add rdi, 16
    mov rsi, rdx
    lea rsp, [stack_top-2048]
    jmp worker_frame

service_tick:
    mov rax, [abs HPET+0xf0]
    cmp rax, [service_due]
    jb schedule.same
    jmp service_late
service_reply:
    mov rcx, [abs HPET+0xf0]
    cmp rcx, [service_due]
    jae service_late
    dec rax
    dec rsi
    or rax, rsi
    jnz service_fault
    mov rbp, [active_service]
    sub rdi, 16
    mov eax, [rbp]
    cmp rax, rdi
    jne service_fault
    xor r8d, r8d
    mov r9, rdx
    jmp service_resume
service_late:
    mov r8, -5
    jmp service_fail
service_fault:
    mov r8, -6
service_fail:
    mov rbp, [active_service]
service_drop:
    ; Eliminar el alias antes de limpiar. La generacion no retrocede.
    xor eax, eax
    mov [service_view], rax
    mov [client_pt+16], rax
    mov [client_pt+32], rax
    mov rcx, cr3
    mov cr3, rcx
    movzx edi, byte [rbp]
    mov [rbp], al
    and edi, 15
    shl edi, 13
    add rdi, POOL
    mov ecx, 1024
    rep stosq
    xor r9d, r9d
service_resume:
    xor eax, eax
    mov [active_service], rax
    mov [service_due], rax
    hot_base
    mov byte [hot(owner)], 3
    jmp map_reader
service_done:
    lea rsp, [stack_top-512-128]
    mov rax, r8
    mov rdx, r9
    jmp return_pair
