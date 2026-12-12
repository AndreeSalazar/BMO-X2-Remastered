; BSP xAPIC. Solo evento local de una cuenta. Sin PIC, PIT, IOAPIC ni DMA.
; IF=0 salvo la ventana limitada. Marco de puerta + tres registros (64 B).
arm_local:
    mov ecx, 0x1b
    rdmsr
    test edx, edx
    jnz reject_clock
    cmp eax, 0xfee00900
    jne reject_clock
    and eax, -4096
    cmp [lapic_pa], rax
    jne reject_clock
    ; Comprobar el tipo UC del indice PAT 3 antes de usar PWT|PCD.
    mov ecx, 0x277
    rdmsr
    shr eax, 24
    jnz reject_clock
    mov eax, 0xfee0001b
    bts rax, 63
    mov [paging_pt+12*8], rax
    invlpg [abs APIC]
    mov rbx, APIC
    mov eax, [rbx+0x30]
    shr eax, 16
    cmp al, 5
    jb unmap_clock
    ; Nada pendiente ni en servicio. El TPR permite el vector reservado.
    mov eax, [rbx+0x80]
    cmp al, 0xe0
    jae unmap_clock
    mov ecx, 0x100
.check:
    mov eax, [rbx+rcx]
    or eax, [rbx+rcx+0x100]
    jnz unmap_clock
    add ecx, 16
    cmp ecx, 0x180
    jb .check
    mov eax, [rbx+0x320]
    mov [saved_timer], eax
    test eax, 0x40000
    jnz unmap_clock
    test eax, 0x10000
    jz unmap_clock
    mov eax, [rbx+0x3e0]
    mov [saved_div], eax
    mov eax, [rbx+0x350]
    mov [saved_lint], eax
    ; Conservar LINT0 salvo ExtINT, que se enmascara temporalmente.
    and eax, 0x700
    cmp eax, 0x700
    jne .svr
    mov eax, [saved_lint]
    or eax, 0x10000
    mov [rbx+0x350], eax
.svr:
    mov eax, [rbx+0xf0]
    mov [saved_svr], eax
    or eax, 0x1ff
    mov [rbx+0xf0], eax
    mov dword [rbx+0x320], 0x100e0
    mov dword [rbx+0x380], 0
    mov dword [rbx+0x3e0], 3
    mov dword [rbx+0x320], 0xe0
    mov dword [armed], 1
    mov dword [rbx+0x380], 65536
    mov ecx, 0x100000
    sti
.poll:
    pause
    cmp dword [delivered], 0
    jne .end
    loop .poll
.end:
    cli
    mov dword [rbx+0x320], 0x100e0
    mov dword [rbx+0x380], 0
    mov dword [armed], 0
    mov eax, [saved_div]
    mov [rbx+0x3e0], eax
    mov eax, [saved_timer]
    mov [rbx+0x320], eax
    mov eax, [saved_svr]
    mov [rbx+0xf0], eax
    mov eax, [saved_lint]
    mov edx, eax
    and edx, 0x700
    cmp edx, 0x700
    jne unmap_clock
    mov [rbx+0x350], eax
unmap_clock:
    mov qword [paging_pt+12*8], 0
    invlpg [abs APIC]
    cmp dword [delivered], 1
    jne reject_clock
    mov al, 4
    call draw
    pop rdi
    pop rsi
    pop rbx
    mov al, 'T'
    out 0xe9, al
    xor eax, eax
    mov edx, 1
    jmp dispatch.return
reject_clock:
    mov al, 'C'
    jmp stop

; IST3. Comprobar origen, vector en servicio y vencimiento antes de EOI.
on_tick:
    cmp rsp, H+4*4096-1024-40
    jne fatal
    cmp qword [rsp+8], 8
    jne fatal
    test word [rsp+16], 512
    jz fatal
    cmp qword [rsp+24], H+4*4096-64
    jne fatal
    cmp qword [rsp], arm_local.poll
    jb fatal
    cmp qword [rsp], arm_local.end
    ja fatal
    cmp dword [armed], 1
    jne fatal
    cmp dword [abs APIC+0x170], 1
    jne fatal
    cmp dword [abs APIC+0x390], 0
    jne fatal
    mov dword [armed], 0
    inc qword [ticks]
    mov dword [abs APIC+0x320], 0x100e0
    mov dword [abs APIC+0xb0], 0
    mov dword [delivered], 1
    and qword [rsp+16], ~512
spurious:
    iretq
