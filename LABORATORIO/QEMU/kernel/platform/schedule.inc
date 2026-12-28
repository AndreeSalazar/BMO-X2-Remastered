; BSP, IF=0. Dos espacios circulares durante el trabajo de A, sin cola dinamica.
; Se entra tras cancelar con RSP=stack_top-64. RAX/RCX/RDX/RSI/RDI volatiles.
start_slices:
    cmp dword [peer_done], 1
    jne fatal
    ; B ya no esta mapeado. Conservar el testigo privado solo para QMP.
    mov rax, cr3
    add rax, 13*PAGE+3
    bts rax, 63
    mov [paging_pt+14*8], rax
    mov rsi, H+14*PAGE
    invlpg [rsi]
    lea rdi, [prior_peer]
    mov ecx, 3
    rep movsq
    lea rdi, [rsi-24]
    xor eax, eax
    mov ecx, 512
    rep stosq
    mov [paging_pt+14*8], rax
    invlpg [rsi]
    ; Marco inicial de B2. Los quince registros empiezan a cero por NOLOAD.
    lea rsi, [clean_fx]
    lea rdi, [worker_fx]
    mov ecx, 64
    rep movsq
    lea rdi, [frame_b+120]
    mov qword [rdi], 0x400900
    mov qword [rdi+8], 0x23
    mov qword [rdi+16], 0x202
    mov qword [rdi+24], 0x402ff0
    mov qword [rdi+32], 0x1b
    mov byte [running], 1
    call arm_slice
    or word [rsp+40], 512
    jmp return_clock

; Un disparo por turno. El respaldo no modifica el credito de WAIT.
arm_slice:
    call watch_arm
    mov eax, [period]
    shr eax, 4
    jz fatal
    mov dword [abs APIC+0x320], 0xe2
    mov [abs APIC+0x380], eax
    cmp [abs APIC+0x380], eax
    jne fatal
    ret

; Fin por SYSCALL de A. No destruir argumentos ni la continuacion.
end_slices:
    mov byte [running], 0
disarm_slice:
    mov dword [abs APIC+0x320], 0x100e2
    mov dword [abs APIC+0x380], 0
    mov dword [abs HPET+0x140], 0
    mov dword [watch_live], 0
    test dword [abs APIC+0x270], 7
    jnz fatal
    test dword [abs APIC+0x260], 0x10000
    jnz fatal
    ret

slice_watch:
    inc dword [slice_rescues]
    jmp switch_task
on_slice:
    cmp dword [abs APIC+0x170], 4
    jne fatal
    cmp dword [abs APIC+0x390], 0
    jne fatal
switch_task:
    ; IST3, interrupcion externa sin error. DF de usuario no rige REP.
    cld
    cmp rsp, H+4*PAGE-1024-40
    jne fatal
    cmp byte [running], 1
    jne fatal
    cmp qword [rsp+8], 0x23
    jne fatal
    cmp qword [rsp+32], 0x1b
    jne fatal
    test word [rsp+16], 512
    jz fatal
    test qword [rsp+16], ~0x10ad7
    jnz fatal
    push rax
    push rbx
    push rcx
    push rdx
    push rsi
    push rdi
    push rbp
    push r8
    push r9
    push r10
    push r11
    push r12
    push r13
    push r14
    push r15
    call disarm_slice
    mov dword [abs APIC+0xb0], 0
    ; Solo aceptar fronteras de instruccion de las tres ventanas Rust.
    ; El verificador reconstruye las mascaras desde el cliente enlazado.
    mov rdx, [rsp+120]
    mov rbx, [rsp+144]
    cmp dword [switches], 128
    jae slice_exhausted
    inc dword [switches]
    mov rax, cr3
    cmp qword [owner], 1
    jne .from_b
    cmp rdx, 0x400880
    jb .outer
    cmp rbx, 0x402fe8
    jne fatal
    sub rdx, 0x400880
    mov rcx, 0x2A02A10421
    jmp .check_a
.outer:
    cmp rbx, 0x402ff0
    jne fatal
    sub rdx, 0x400066
    mov ecx, 0x429
.check_a:
    call check_resume
    fxsave64 [peer_fx]
    lea rdi, [frame_a]
    lea rbp, [frame_b]
    lea rdx, [rax+12*PAGE+7]
    fxrstor64 [worker_fx]
    jmp .select
.from_b:
    cmp qword [owner], 2
    jne fatal
    cmp rbx, 0x402ff0
    jne fatal
    sub rdx, 0x400900
    mov rcx, 0x405201012201
    call check_resume
    fxsave64 [worker_fx]
    lea rdi, [frame_b]
    lea rbp, [frame_a]
    lea rdx, [rax+6*PAGE+7]
    fxrstor64 [peer_fx]
.select:
    mov rsi, rsp
    mov ecx, 20
    rep movsq
    mov [client_pd+16], rdx
    mov cr3, rax
    xor byte [owner], 3
    call arm_slice
restore_task:
    mov rsp, rbp
    pop r15
    pop r14
    pop r13
    pop r12
    pop r11
    pop r10
    pop r9
    pop r8
    pop rbp
    pop rdi
    pop rsi
    pop rdx
    pop rcx
    pop rbx
    pop rax
    iretq
slice_exhausted:
    ; Presupuesto par. Se agota en A y no se acredita su WAIT.
    mov byte [running], 0
    mov rbx, APIC
    jmp stop_local

check_resume:
    cmp rdx, 64
    jae fatal
    bt rcx, rdx
    jnc fatal
    ret
