; R10 xAPIC UC. Solo IRQ 48 con IF=1 dentro de sleep_once.
; RAX volatil, resto preservado. CALL usa 8 B, marco hardware de 40 B en IST3.
timer_open:
    mov eax, [r10+0x20]
    shr eax, 24
    cmp eax, r8d
    jne unexpected
    cmp dword [r10+0x80], 0
    jne unexpected
    mov ecx, 0x100
.scan:
    mov eax, [r10+rcx]
    or eax, [r10+rcx+0x100]
    jnz unexpected
    add ecx, 16
    cmp ecx, 0x180
    jb .scan
    test dword [r10+0x320], 0x10000
    jz unexpected
    mov dword [r10+0x350], 0x10000
    mov dword [r10+0x360], 0x10000
    mov dword [r10+0xf0], 0x13f
    mov dword [r10+0x3e0], 3
    call sleep_once
    test r8d, r8d
    jz master_ready
    jmp partition

sleep_once:
    mov dword [r9+ARMED], 1
    mov dword [r10+0x320], 48
.arm:
    mov dword [r10+0x380], PERIOD
    cmp dword [r10+0x380], PERIOD
    jne unexpected
    sti
    hlt
.woke:
    cli
    cmp dword [r9+ARMED], 0
    jne unexpected
    ret

local_irq:
    lea rax, [r9+IRQ_TOP-40]
    cmp rsp, rax
    jne unexpected
    lea rax, [sleep_once.woke]
    cmp [rsp], rax
    jne unexpected
    cmp qword [rsp+8], 8
    jne unexpected
    cmp qword [rsp+32], 16
    jne unexpected
    mov rax, [r9+STACK_PTR]
    sub rax, 8
    cmp [rsp+24], rax
    jne unexpected
    mov eax, [rsp+16]
    and eax, 0x600
    cmp eax, 0x200
    jne unexpected
    cmp dword [r9+ARMED], 1
    jne unexpected
    bt dword [r10+0x110], 16
    jnc unexpected
    mov dword [r10+0x320], 0x10030
    mov dword [r10+0x380], 0
    mov dword [r10+0xb0], 0
    inc dword [r9+TICKS]
    mov dword [r9+ARMED], 0
    iretq
