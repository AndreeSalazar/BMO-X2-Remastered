; Dos clientes cerrados. BSP. IF=DF=0. Sin FX heredado ni pila de usuario en CPL0.
wake_fault:
    mov eax, 1
    cpuid
    and edx, 0x07010230
    cmp edx, 0x07010230
    jne fatal
    mov eax, 0x80000001
    cpuid
    test edx, 1<<11
    jz fatal
    mov rax, cr0
    test eax, 12
    jnz fatal
    mov rax, cr4
    test eax, (1<<18) | (1<<21)
    jnz fatal
    or rax, 0x600
    mov cr4, rax
    fxrstor64 [clean_fx]
    mov ecx, 0xc0000081
    xor eax, eax
    mov edx, 8
    wrmsr
    inc ecx
    lea rax, [dispatch]
    mov rdx, rax
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    mov ecx, 0xc0000080
    rdmsr
    bts eax, 0
    wrmsr
    mov al, 2
    call draw
    push 0x1b
    push 0x402ff0
    push 2
    push 0x23
    push 0x400000
clear_user:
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

; Marco fijo, 40 B. INVOKE y WAIT. El estado del slot limita cada transicion.
dispatch:
    mov r11, rsp
    lea rsp, [stack_top]
    cmp r11, 0x402ff0
    jne fatal
    cmp qword [owner], 2
    je peer_call
    cmp qword [owner], 1
    jne fatal
    test rdx, rdx
    jnz fatal
    push 0x1b
    push r11
    push 2
    push 0x23
    push rcx
    cmp byte [running], 0
    je .route
    cmp rcx, 0x400072
    jne fatal
    call end_slices
.route:
    cmp rcx, 0x40002e
    je .release
    cmp rcx, 0x40003e
    jne .clock
.release:
    cmp rax, 1
    jne fatal
    cmp rsi, 2
    jne fatal
    cmp rdi, 0x10004
    jne .deny
    cmp [snapshot_grant], rdi
    jne .deny
    mov rax, [owner]
    cmp [snapshot_grant+8], al
    jne .deny
    cmp qword [snapshot_grant+8], 0x40401
    jne .deny
    cmp dword [peer_done], 0
    je start_peer
.resume_release:
    mov qword [snapshot_grant+8], 0
    mov qword [client_pt+32], 0
    invlpg [abs SNAP]
    push rdi
    push rsi
    push rdx
    mov al, 3
    call draw
    pop rdx
    pop rsi
    pop rdi
    xor eax, eax
    jmp .return
.deny:
    mov rax, -2
.return:
    xor ecx, ecx
    xor r11d, r11d
    iretq
.clock:
    cmp qword [snapshot_grant+8], 0
    jne fatal
    cmp qword [client_pt+32], 0
    jne fatal
    cmp rcx, 0x400055
    je .valid
    cmp rcx, 0x400066
    je .valid
    cmp rcx, 0x400072
    je .valid
    cmp rcx, 0x400084
    je .valid
    cmp rcx, 0x40009b
    jne fatal
.valid:
    cmp [timer_grant], rdi
    jne .deny
    test rax, rax
    jz .wait
    cmp rax, 1
    jne fatal
    cmp rdi, 0x10005
    jne .deny
    cmp rcx, 0x400066
    je .cancel
    cmp rcx, 0x400055
    jne fatal
    cmp rsi, 1
    jne fatal
    cmp qword [timer_grant+8], 0x20501
    jne .deny
    mov qword [timer_grant+8], 0
    mov al, 'R'
    out 0xe9, al
    push rbx
    push rsi
    push rdi
    jmp arm_local
.cancel:
    cmp rsi, 2
    jne fatal
    cmp qword [timer_grant+8], 0x40501
    jne .deny
    push rbx
    push rsi
    push rdi
    mov rbx, APIC
    jmp cancel_local
.wait:
    test rsi, rsi
    jnz fatal
    cmp qword [timer_grant+8], 0x10501
    jne .deny
    cmp rdi, 0x20005
    je .next
    cmp rdi, 0x10005
    jne .deny
    cmp rcx, 0x400072
    jne fatal
    mov qword [timer_grant], 0x20005
    mov rax, -5
    jmp .return
.next:
    cmp rcx, 0x40009b
    jne fatal
    mov qword [timer_grant+8], 0
    push rbx
    push rsi
    push rdi
    mov rbx, APIC
    mov byte [wait_state], WAIT_PENDING
    mov eax, [period]
    jmp arm_wait

; #PF de lectura CPL3 tras la retirada, 48 B en IST1. No reanudar.
on_page:
    cmp rsp, H+6*4096-48
    jne fatal
    cmp qword [rsp], 4
    jne fatal
    cmp qword [rsp+16], 0x23
    jne fatal
    cmp qword [rsp+32], 0x402ff0
    jne fatal
    cmp qword [rsp+40], 0x1b
    jne fatal
    mov rax, cr2
    cmp rax, SNAP
    jne fatal
    cmp qword [owner], 2
    je peer_fault
    cmp qword [rsp+8], 0x4000af
    jne fatal
    cmp qword [ticks], 1
    jne fatal
    mov al, 5
    call draw
    mov al, 'P'
    jmp stop
fatal:
    cli
    mov al, 'X'
stop:
    out 0xe9, al
.halt:
    hlt
    jmp .halt

section .state progbits alloc write align=16
align 16, db 0
clean_fx:
    dw 0x037f
    times 22 db 0
    dd 0x1f80
    times 484 db 0
section .text
