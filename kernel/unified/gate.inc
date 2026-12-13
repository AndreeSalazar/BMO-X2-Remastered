; Un BSP. Solo desde el gestor con su marco de 128 B, IF=DF=0.
; RBX=slot 0/1, RBP=par token/PTE. R8-R15 ya guardados.
service_gate:
    cmp byte [hot(closed)], 0
    jne .no
    cmp rax, 1
    jne .no
    mov ebx, edi
    and ebx, 1
    imul ebp, ebx, 16
    add rbp, service_slots
    cmp qword [rbp+8], 0
    jne .live
    mov rcx, [rx]
    test rcx, rcx
    jz .no
    lea rcx, [rcx+rbx+3]
    cmp rdi, rcx
    jne .no
    dec rsi
    or rsi, rdx
    jnz .no
    cmp word [rbp+2], -1
    je .no
    inc word [rbp+2]
    lea eax, [rbx+16]
    mov [rbp], al
    mov rdx, [rbp]
    mov rax, cr3
    shl ebx, 13
    lea rcx, [rax+rbx+21*PAGE+7]
    bts rcx, 63
    mov [rbp+8], rcx
    shr ebx, 13
    mov [rbx*8+client_pt+32], rcx
    mov cr3, rax
    xor eax, eax
    jmp return_pair
.no:
    jmp refuse
.live:
    cmp rdi, [rbp]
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
    mov rax, [rbp+8]
    mov qword [client_pt+40], 0
    sub rax, 2
    mov [client_pt+32], rax
    sub rax, PAGE-2
    mov [client_pt+16], rax
    mov rax, cr3
    mov cr3, rax
    fxrstor64 [blank_fx]
    add rdi, 16
    mov rsi, rdx
    lea rsp, [stack_top-2048]
    jmp worker_frame

; Reloj y SYSCALL de la instancia activa. Nunca reanudar su marco.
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
    cmp [rbp], rdi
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
    xor eax, eax
    lea rdi, [client_pt+16]
    mov ecx, 4
    rep stosq
    mov edi, [rbp+8]
    mov [rbp+8], rax
    mov rcx, cr3
    mov cr3, rcx
    sub edi, ecx
    and edi, 0x2000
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
