; Variante Q35 TCG de un clip. Ni puerto ni PA provienen de CPL3.
%ifdef AC97_QUEUE
%define AC_CFG 0x80005000
%define AC_RID 0x50
%define AC_DMA_PAGES 30
%define AC_DESCRIPTORS 32
%else
%define AC_CFG 0x8000d800
%define AC_RID 0xd8
%define AC_DMA_PAGES 22
%define AC_DESCRIPTORS 23
%endif
%define AC_STATE (H+501*PAGE)
%define AC_NAM (AC_STATE+0x110)
%define AC_NABM (AC_STATE+0x112)
%define AC_POS (AC_STATE+0x114)
%ifdef AC97_REVOKE
    %define AC_PT (H+502*PAGE)
    %define AC_CMD (H+503*PAGE)
    %define AC_OLD_ACK 560
    %define AC_NEW_ACK 1072
%endif

section .text
ac97_prepare:
    ; Antes de publicar CR3. Dos paginas supervisor, ninguna escritura DMA.
    mov eax, 0x40000000
    cpuid
    xor ebx, 0x54474354
    xor ecx, 0x43544743
    xor edx, 0x47435447
    or ebx, ecx
    or ebx, edx
    jnz domain_stop
    mov eax, AC_CFG
    call pci_read
    cmp eax, 0x24158086
    jne domain_stop
%ifdef AC97_QUEUE
    mov eax, AC_CFG+0x3c
    call pci_read
    cmp ax, 0x010b
    jne domain_stop
    cmp byte [irq_line], 11
    je domain_stop
%endif
    mov eax, 0x400
    call ac97_command
    cmp ax, 0x400
    jne domain_stop
    extern ac97_delta, ac97_dte_delta, doom_data_delta
    lea rax, [r14+ac97_delta+PAGE]
    bts rax, 61
    lea rdi, [ac97_pt+8]
%ifndef AC97_REVOKE
    lea rdx, [rax-PAGE+1]
%endif
    or ax, 0x203
    mov [ac97_dte+32*AC_RID], rax
    mov dword [ac97_dte+32*AC_RID+8], 2
%ifdef AC97_REVOKE
    call ac97_fill_pt
%else
    mov [rdi], rdx
    add rdi, 8
    lea rax, [r14+doom_data_delta]
    add rax, DOOM_AC97_PCM
    or al, 1
    bts rax, 61
    mov ecx, AC_DMA_PAGES
.map:
    stosq
    add rax, PAGE
    loop .map
%endif
    lea rax, [r14+ac97_delta+3]
    bts rax, 63
%ifdef AC97_REVOKE
    lea rdi, [paging_pt+501*8]
    stosq
    add rax, PAGE
    stosq
    lea rax, [r14+15*PAGE+3]
    bts rax, 63
    stosq
%else
    mov [paging_pt+501*8], rax
%endif
%ifdef AC97_QUEUE
%ifndef AC97_RECOVER
    jmp ac97_descriptors
section .aux
ac97_descriptors:
%endif
%endif
    lea rdi, [ac97_bdl]
    mov eax, 0x2000
%ifdef AC97_REVOKE
ac97_write_bdl:
%endif
    mov ecx, AC_DESCRIPTORS
.lot:
    stosd
    mov edx, eax
%ifdef AC97_QUEUE
    mov eax, 0x80000780
%else
    mov eax, 1920
%endif
    stosd
    lea eax, [rdx+3840]
    loop .lot
    ret

%ifdef AC97_QUEUE
section .aux
%endif
ac97_command:
    push rax
    mov eax, AC_CFG+4
    mov dx, 0xcf8
    out dx, eax
    mov dl, 0xfc
    pop rax
    out dx, ax
    in ax, dx
    ret

section .aux
ac97_gate:
%ifdef AC97_RECOVER
    mov r8, AC_STATE+0x100
    movzx r9d, byte [r8+0x15]
    shl r9d, 16
    add r9d, 0x1000a
    cmp rdi, r9
%else
    cmp rdi, 0x1000a
%endif
    jne scanline
    cmp byte [closed], 0
    jne refuse
%ifndef AC97_RECOVER
    mov r8, AC_STATE+0x100
%endif
%ifdef AC97_QUEUE
    cmp rsi, 1
    jne ac97_queue_gate
    cmp eax, 1
    jne pair_gate.invalid
%endif
    test rdx, rdx
    jnz pair_gate.invalid
%ifndef AC97_QUEUE
    test eax, eax
    jz .poll
    cmp rsi, 1
    jne pair_gate.invalid
%endif
    cmp byte [r8+0x14], 0
    jne refuse
%ifdef AC97_REVOKE
    cmp byte [r8+0x15], 0
    je .unmapped
    call ac97_publish_next
.unmapped:
%endif
    mov eax, 1
    call ac97_command
    cmp ax, 1
    jne domain_stop
%ifdef AC97_REVOKE
    mov eax, AC_CFG+0x10
    call pci_read
    cmp eax, 0x6001
    jne domain_stop
    mov eax, AC_CFG+0x14
    call pci_read
    cmp eax, 0x6401
    jne domain_stop
    mov word [r8+0x12], 0x6400
    mov edx, 0x642c
    mov eax, 2
    out dx, eax
    mov dx, 0x6000
%else
    mov eax, AC_CFG+0x10
    call pci_read
    test al, 1
    jz domain_stop
    and eax, -256
    cmp ax, 0x1000
    jb domain_stop
    mov [r8+0x10], ax
    mov eax, AC_CFG+0x14
    call pci_read
    test al, 1
    jz domain_stop
    and eax, -64
    cmp ax, 0x1000
    jb domain_stop
    mov [r8+0x12], ax
    lea edx, [rax+0x2c]
    mov eax, 2
    out dx, eax
    mov dx, [r8+0x10]
%endif
    xor eax, eax
    out dx, ax
    add dx, 2
    out dx, ax
    add dx, 0x16
    out dx, ax
    mov dx, [r8+0x12]
    add dx, 0x1b
    mov al, 2
    out dx, al
    sub dx, 11
    mov eax, 0x1000
%ifdef AC97_REVOKE
    cmp byte [r8+0x15], 0
    je .list_ready
    mov eax, 0x40000
.list_ready:
%endif
    out dx, eax
    add dx, 5
%ifdef AC97_QUEUE
    mov al, 15
%else
    mov al, 22
%endif
    out dx, al
    mov eax, 5
%ifdef AC97_RECOVER
    cmp byte [r8+0x15], 0
    jne .device_on
    or ah, 4
.device_on:
    mov r9d, eax
%endif
    call ac97_command
%ifdef AC97_RECOVER
    cmp ax, r9w
%else
    cmp ax, 5
%endif
    jne domain_stop
    mov dx, [r8+0x12]
    add dx, 0x1b
%ifdef AC97_QUEUE
    mov al, 0x15 ; RUN + IOC y fin de LVI. Solo IRQ11 en reposo del BSP.
%else
    mov al, 1
%endif
    out dx, al
    inc byte [r8+0x14]
    jmp success
%ifndef AC97_QUEUE
.poll:
    test rsi, rsi
    jnz pair_gate.invalid
    cmp byte [r8+0x14], 1
    jne refuse
    mov dx, [r8+0x12]
    add dx, 0x16
    in ax, dx
    test al, 16
    jnz .error
    and al, 5
    cmp al, 5
    jne would_block
    call ac97_stop
    inc byte [r8+0x14]
    jmp success
.error:
    call ac97_stop
    jmp domain_fault
%endif

%ifndef AC97_QUEUE
section .text
%endif
ac97_stop:
    mov dx, [abs AC_NABM]
    add dx, 0x1b
    xor eax, eax
    out dx, al
%ifdef AC97_RECOVER
    sub dx, 5
    in ax, dx
    test al, 1
    jz domain_stop
    movzx r10d, ax
%endif
    mov ax, 0x400
    call ac97_command
    cmp ax, 0x400
    jne domain_stop
    ret

%ifdef AC97_QUEUE
section .text
ac97_queue_gate:
    cmp rsi, 2
    jne .control
    cmp eax, 1
    jne pair_gate.invalid
    cmp rdx, 31
    ja pair_gate.invalid
    cmp byte [r8+0x14], 1
    jne refuse
    mov eax, edx
    mov dx, [r8+0x12]
    add dx, 0x15
    out dx, al
    jmp success
.control:
    test rdx, rdx
    jnz pair_gate.invalid
    cmp byte [r8+0x14], 1
    jne refuse
    test eax, eax
    jz .receipt
%ifdef AC97_RECOVER
    cmp rsi, 4
    je ac97_cancel_unheard
%endif
    cmp rsi, 3
    jne pair_gate.invalid
    mov al, [r8+0x1a]
    and al, 5
    cmp al, 5
    jne would_block
    call ac97_stop
%ifdef AC97_REVOKE
    call ac97_flush_pt
%endif
    inc byte [r8+0x14]
    jmp success
.receipt:
    test rsi, rsi
    jnz pair_gate.invalid
    mov rdx, [r8+0x18] ; CIV/LVI/SR e IRQ, no lectura especulativa del dispositivo.
    xor eax, eax
    jmp return_pair

%ifdef AC97_RECOVER
ac97_cancel_unheard:
    cmp byte [r8+0x15], 0
    jne refuse
    mov dx, [r8+0x12]
    add dx, 0x14
    in eax, dx
    test eax, 0x10000
    jnz refuse
    mov r9d, eax
    call ac97_stop
%ifdef AC97_REVOKE
    call ac97_flush_pt
%endif
    mov word [r8+0x14], 0x100
    shl r10, 32
    lea rdx, [r9+r10]
    xor eax, eax
    jmp return_pair
section .text
%endif
ac97_on_irq:
    push rdx
    mov dx, [abs AC_NABM]
    add dx, 0x14
    in eax, dx
%ifdef AC97_RECOVER
    test eax, 0x1c0000
    jz .eoi ; Una INTx retenida no confirma ningun descriptor.
    mov [abs AC_STATE+0x118], eax
    shr eax, 16
%else
    mov [abs AC_STATE+0x118], eax
    shr eax, 16
    test al, 0x1c
    jz domain_stop
%endif
    add dx, 2
    and al, 0x1c
    out dx, ax
    inc dword [abs AC_STATE+0x11c]
.eoi:
    pop rdx
%ifdef AC97_RECOVER
    mov byte [reason], 2
    jmp device_irq.audio_eoi
%else
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    mov byte [reason], 2
    and qword [rsp+16], ~512
    iretq
%endif
%endif

%ifdef AC97_REVOKE
%include "doom_ac97_revoke.inc"
%endif

section .doom_ac97 nobits alloc noexec write align=4096
global ac97_bdl, ac97_dte
ac97_dte: resb 8192
ac97_bdl: resb 4096
ac97_pt: resb 4096

section .aux
