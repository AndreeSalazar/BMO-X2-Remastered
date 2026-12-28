; SYSCALL. RDI=token, RSI=operacion, RDX=dato. El gestor usa dos canales.
; Marco de 128 B por contexto. IF y DF borrados por FMASK. Sin red zone.
dispatch:
    mov r11, rsp
    mov rsp, [current_top]
    cmp r11, 0x402400
    jb invalid_frame
    cmp r11, 0x402ff0
    ja invalid_frame
    cmp rcx, 0x400005
    jne invalid_frame
    push 0x1b
    push r11
    push 0x202
    push 0x23
    push rcx
    push rbx
    push rbp
    push rsi
    push rdi
    push r8
    push r9
    push r10
    push r12
    push r13
    push r14
    push r15
    mov rcx, [abs HPET+0xf0]
    cmp rcx, [session_end]
    jae session_fail
    mov rbx, [owner]
    cmp rbx, 2
    ja domain_stop
    test ebx, ebx
    jnz reply_gate
    cmp rax, 1
    ja unknown
    test rdi, rdi
    jz denied
    cmp rdi, [domain_handle]
    je factory
    lea rbp, [slots]
    cmp rdi, [rbp+Slot.token]
    je .match
    add rbp, Slot_size
    inc ebx
    cmp rdi, [rbp+Slot.token]
    jne denied
.match:
    cmp qword [rbp+Slot.meta], META_CHANNEL
    jne denied
    mov rcx, [rbp+Slot.epoch]
    dec rcx
    cmp rcx, 65534
    ja denied
    inc ecx
    shl rcx, 16
    lea rcx, [rcx+rbx+16]
    cmp rdi, rcx
    jne denied
    test rax, rax
    jz .wait
    cmp rsi, 2
    je .destroy
    cmp rsi, 1
    jne invalid
    cmp qword [rbp+Slot.full], 0
    jne busy
    mov [rbp+Slot.word], rdx
    mov qword [rbp+Slot.full], 1
    inc qword [sent]
    jmp ok
.wait:
    or rsi, rdx
    jnz invalid
    jmp run_worker
.destroy:
    test rdx, rdx
    jnz invalid
    xor r8d, r8d
    jmp release_slot

; El token de respuesta pertenece a la instancia activa. Se conserva
; su marco hasta que WAIT del gestor entregue la siguiente palabra.
reply_gate:
    cmp rcx, [deadline]
    jae overdue
    cmp rax, 1
    ja unknown
    jne denied
    dec ebx
    mov ecx, ebx
    shl ecx, 6
    lea rbp, [slots]
    add rbp, rcx
    cmp rdi, [rbp+Slot.reply]
    jne denied
    lea ecx, [rbx+META_REPLY+1]
    cmp [rbp+Slot.worker], rcx
    jne denied
    mov rcx, [rbp+Slot.epoch]
    dec rcx
    cmp rcx, 65534
    ja denied
    inc ecx
    shl rcx, 16
    lea rcx, [rcx+rbx+32]
    cmp rdi, rcx
    jne denied
    cmp rsi, 1
    jne invalid
    cmp qword [rbp+Slot.full], 1
    jne domain_stop
    mov ecx, ebx
    shl ecx, 9
    fxsave64 [rcx+FX+1024]
    xor r8d, r8d
    mov r9, rdx
    mov [rbp+Slot.full], r8
    mov [rbp+Slot.word], r8
    inc qword [answered]
    jmp restore_manager

; Fabrica de una imagen medida, dos slots sin herencia. El tope de
; generacion retira el slot antes de que pueda volver a cero.
factory:
    cmp rdi, 0x10003
    jne denied
    cmp qword [factory_meta], META_FACTORY
    jne denied
    test rax, rax
    jz denied
    test rdx, rdx
    jnz invalid
    cmp rsi, 2
    je finish
    cmp rsi, 1
    jne invalid
    lea rbp, [slots]
.select:
    cmp qword [rbp+Slot.meta], 0
    jne .next
    cmp qword [rbp+Slot.epoch], 65535
    jb .claim
.next:
    add rbp, Slot_size
    inc ebx
    cmp ebx, 2
    jb .select
    jmp busy
.claim:
    inc qword [rbp+Slot.epoch]
    mov rdx, [rbp+Slot.epoch]
    shl rdx, 16
    lea rdx, [rdx+rbx+16]
    mov [rbp+Slot.token], rdx
    lea rcx, [rdx+16]
    mov [rbp+Slot.reply], rcx
    lea ecx, [rbx+META_REPLY+1]
    mov [rbp+Slot.worker], rcx
    mov rcx, rbx
    shl ecx, 13
    add rcx, [pool_pa]
    add rcx, PAGE+7
    bts rcx, 63
    lea rdi, [client_pt+32]
    mov [rdi+rbx*8], rcx
    mov rcx, cr3
    mov cr3, rcx
    mov qword [rbp+Slot.meta], META_CHANNEL
    inc qword [created]
    xor eax, eax
    jmp return_user
unknown:
    mov rax, -1
    jmp empty
denied:
    inc qword [rejected]
    mov rax, -2
    jmp empty
invalid:
    mov rax, -3
    jmp empty
busy:
    inc qword [pressure]
    mov rax, -4
    jmp empty
ok:
    xor eax, eax
empty:
    xor edx, edx
    jmp return_user
