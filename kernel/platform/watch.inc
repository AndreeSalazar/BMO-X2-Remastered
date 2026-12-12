; Q35, BSP 0, IF=0. Comparador 2 libre, FSB al vector 208. Sin IRQ de linea.
; RBX=xAPIC, RDI conserva la cuenta. Solo RAX, RDX y RSI volatiles, retorno 8 B.
watch_open:
    cmp dword [rbx+0x20], 0
    jne .reject
    mov eax, 0xfed0001b
    bts rax, 63
    mov [paging_pt+13*8], rax
    invlpg [abs HPET]
    mov rsi, HPET
    cmp dword [rsi+4], 10000000
    jne .reject
    mov eax, [rsi]
    and eax, 0x3f00
    cmp eax, 0x2200
    jne .reject
    mov eax, [rsi+0x10]
    mov [old_control], eax
    test eax, 2
    jnz .reject
    test eax, 1
    jnz .check
    mov eax, [rsi+0x100]
    or eax, [rsi+0x120]
    test al, 4
    jnz .reject
.check:
    mov eax, [rsi+0x140]
    mov [old_config], eax
    and eax, 0x812c
    cmp eax, 0x8020
    jne .reject
    mov rax, [rsi+0x148]
    mov [old_compare], rax
    mov rax, [rsi+0x150]
    mov [old_route], rax
    mov rax, 0xfee00000000000d0
    mov [rsi+0x150], rax
    mov dword [rsi+0x10], 1
    mov dword [watch_ready], 1
    ret
.reject:
    add rsp, 8
    mov qword [paging_pt+13*8], 0
    invlpg [abs HPET]
    jmp unmap_clock

watch_arm:
    mov rsi, HPET
    mov rax, [rsi+0xf0]
    cmp byte [running], 1
    jne .sleep
    add rax, 5000000
    jmp .save
.sleep:
    cmp dword [wakeups], 3
    ja .again
    je .event
    add rax, 18000000
    jmp .save
.event:
    add rax, 11000000
.save:
    mov [watch_deadline], rax
.again:
    cmp rax, [watch_deadline]
    ja .late
    mov rax, [watch_deadline]
    mov [rsi+0x148], rax
    mov dword [watch_live], 1
    mov dword [rsi+0x140], 0x4004
    mov edx, [rsi+0x140]
    and edx, 0x4004
    cmp edx, 0x4004
    jne .late
    cmp [rsi+0xf0], rax
    jae .late
    ret
.late:
    cmp byte [running], 0
    jne fatal
    add rsp, 8
    jmp stop_local

watch_close:
    mov rsi, HPET
    mov dword [rsi+0x140], 0
    mov dword [watch_live], 0
    mov eax, [old_control]
    mov [rsi+0x10], eax
    mov rax, [old_route]
    mov [rsi+0x150], rax
    mov rax, [old_compare]
    mov [rsi+0x148], rax
    mov eax, [old_config]
    mov [rsi+0x140], eax
    mov dword [watch_ready], 0
    mov qword [paging_pt+13*8], 0
    invlpg [abs HPET]
    ret
