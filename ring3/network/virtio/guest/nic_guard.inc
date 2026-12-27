; Q35-only guardian. The device protocol runs in CPL3, this controls
; PCI bus mastering and AMD-Vi translations only. No physical use.
%define NIC_CFG 0x80003000
%define NIC_RID 0x30
%define NIC_BASE 0xc000000000
%define NIC_IOVA 0x100000
%define IOMMU_MMIO (H+0x100000)
%define IOMMU_RING (H+0x102000)
%define NIC_SUP (H+0x104000)
%define NIC_USER 0x600000
%macro pa 2
    lea %1, [%2]
    mov rdx, H
    sub %1, rdx
    add %1, r14
%endmacro

section .text
virtual_only:
    mov eax, 1
    cpuid
    bt ecx, 31
    jnc domain_stop
    mov eax, 0x40000000
    cpuid
    cmp ebx, 0x54474354
    jne domain_stop
    ret

pci_read:
    mov dx, 0xcf8
    out dx, eax
    mov dx, 0xcfc
    in eax, dx
    ret

; Disable BME before exposing any MMIO or IOMMU programming.
; Specific Q35 PCI identity and known modern capability offsets.
nic_cpu_maps:
    pa rax, nic_arena_end
    cmp rax, 128*1024*1024
    ja domain_stop
    mov eax, 0x80001000
    call pci_read
    cmp eax, 0x14191022
    jne domain_stop
    mov eax, NIC_CFG
    call pci_read
    cmp eax, 0x10411af4
    jne domain_stop
    mov eax, NIC_CFG+0x20
    call pci_read
    cmp eax, 0xc
    jne domain_stop
    mov eax, NIC_CFG+0x24
    call pci_read
    cmp eax, 0xc0
    jne domain_stop
    mov eax, NIC_CFG+0x40
    call pci_read
    cmp eax, 0x01100009
    jne domain_stop
    mov eax, NIC_CFG+0x70
    call pci_read
    cmp eax, 0x02146009
    jne domain_stop
    mov eax, NIC_CFG+4
    call pci_read
    and eax, 0xffff
    mov [initial_command], rax
    and ax, ~4
    or ax, 0x402                    ; memory enable, disable INTx
    out dx, ax
    in ax, dx
    test ax, 4
    jnz domain_stop
    mov qword [nic_phase], 1
    ; Private supervisor pages for DTE, PT, command and completion.
    lea rsi, [nic_state]
    pa rax, nic_state
    mov rbx, H
    sub rsi, rbx
    shr rsi, 12
    or eax, 3
    bts rax, 63
    mov ecx, 5
.maps:
    mov [paging_pt+rsi*8], rax
    inc rsi
    add rax, PAGE
    loop .maps
    mov rax, 0x80000000fed8001b
    mov [paging_pt+256*8], rax
    add rax, 0x2000
    mov [paging_pt+258*8], rax
    mov rax, 0x800000c00000001b
    mov [paging_pt+260*8], rax
    ; Supervisor needs these three page-table pages after CR3 switch
    ; solely for revoking user aliases. No U bit.
    mov rbx, H
    lea rsi, [client_pd]
    sub rsi, rbx
    shr rsi, 12
    pa rax, client_pd
    or eax, 3
    bts rax, 63
    mov [paging_pt+rsi*8], rax
    lea rsi, [guest_pts+2*PAGE]
    sub rsi, rbx
    shr rsi, 12
    pa rax, guest_pts+2*PAGE
    or eax, 3
    bts rax, 63
    mov [paging_pt+rsi*8], rax
    add rax, PAGE
    mov [paging_pt+rsi*8+8], rax
    ; User common configuration, device config RO, notify. ISR/MSI-X absent.
    lea rax, [guest_pts+3*PAGE]
    sub rax, rbx
    add rax, r14
    or eax, 7
    mov [client_pd+3*8], rax
    mov rax, 0x800000c00000001f
    mov [guest_pts+(NIC_USER/PAGE)*8], rax
    add rax, 0x2000
    and al, ~2
    mov [guest_pts+(NIC_USER/PAGE+2)*8], rax
    add rax, 0x1000
    or al, 2
    mov [guest_pts+(NIC_USER/PAGE+3)*8], rax
    ret

nic_grant:
    ; No earlier translation engine or active device. Command queue new.
    lea r11, [abs IOMMU_MMIO]
    cmp qword [r11+0x18], 0
    jne domain_stop
    pa rax, nic_pt
    or eax, 0x203
    bts rax, 61
    bts rax, 62
    mov [nic_dte+NIC_RID*32], rax
    mov qword [nic_dte+NIC_RID*32+8], 1
    pa rax, nic_arena
    or eax, 1
    lea rdi, [nic_pt+(NIC_IOVA/PAGE)*8]
    xor ecx, ecx
.leaf:
    mov r8, rax
    ; descriptor+avail+TX read; used read/write; RX data write.
    cmp ecx, 2
    je .used
    cmp ecx, 5
    je .used
    cmp ecx, 6
    jb .read
    cmp ecx, 10
    jb .write
    jmp .read
.used:
    bts r8, 61
.write:
    bts r8, 62
    jmp .store
.read:
    bts r8, 61
.store:
%ifdef DENY_TX
    cmp ecx, 10
    jne .put
    xor r8d, r8d
.put:
%endif
    mov [rdi+rcx*8], r8
    add rax, PAGE
    inc ecx
    cmp ecx, 14
    jb .leaf
    lea rsi, [nic_dte+NIC_RID*32]
    lea rdi, [nic_ack+0x100]
    mov ecx, 4
    rep movsq
    lea rsi, [nic_pt+(NIC_IOVA/PAGE)*8]
    lea rdi, [nic_ack+0x200]
    mov ecx, 14
    rep movsq
    pa rax, nic_dte
    or eax, 1
    mov [r11], rax
    cmp [r11], rax
    jne domain_stop
    pa rax, nic_cmd
    bts rax, 59
    mov [r11+8], rax
    cmp [r11+8], rax
    jne domain_stop
    mov qword [nic_cmd], 0
    mov rax, 0x2000000000000000 | NIC_RID
    mov [nic_cmd], rax
    mov qword [r11+0x18], 0x1001
    cmp qword [r11+0x18], 0x1001
    jne domain_stop
    mov eax, 16
    call nic_acknowledge
    mov qword [nic_phase], 2
    ; Enable the single verified endpoint after translation fence.
    mov eax, NIC_CFG+4
    call pci_read
    or ax, 4
    out dx, ax
    in ax, dx
    test ax, 4
    jz domain_stop
    movzx eax, ax
    mov [granted_command], rax
    mov qword [nic_phase], 3
    mov al, 'G'
    out 0xe9, al
    ret

; EAX points to next command. Completion storage validated before use.
nic_acknowledge:
    cmp eax, 4096-16
    ja domain_stop
    lea rdi, [nic_cmd]
    add rdi, rax
    add eax, 16
    mov ecx, eax
    pa rax, nic_ack
    or rax, 1
    bts rax, 60
    mov [rdi], rax
    mov [rdi+8], rcx
    lea rdx, [abs IOMMU_RING]
    mov [rdx+8], rcx
    mov eax, 0x100000
.wait:
    cmp [nic_ack], rcx
    je .done
    pause
    dec eax
    jnz .wait
    jmp domain_stop
.done:
    cmp [rdx], rcx
    jne domain_stop
    mov [last_ack], rcx
    ret

nic_revoke:
    ; Never trust registers restored from CPL3.
    mov r14, cr3
    sub r14, 5*PAGE
    cmp qword [nic_phase], 3
    jne domain_stop
    ; Stop bus mastering first, verify reset before revoke.
    mov eax, NIC_CFG+4
    call pci_read
    and ax, ~4
    out dx, ax
    in ax, dx
    test ax, 4
    jnz domain_stop
    movzx eax, ax
    mov [final_command], rax
    mov r11, NIC_SUP
    mov byte [r11+20], 0
    mov ecx, 0x100000
.reset:
    cmp byte [r11+20], 0
    je .reset_done
    pause
    loop .reset
    jmp domain_stop
.reset_done:
    mov qword [nic_dte+NIC_RID*32], 0
    mov qword [nic_dte+NIC_RID*32+8], 0
    lea rdi, [nic_pt+(NIC_IOVA/PAGE)*8]
    xor eax, eax
    mov ecx, 14
    rep stosq
    lea rdi, [nic_cmd+32]
    mov rax, 0x2000000000000000 | NIC_RID
    stosq
    xor eax, eax
    stosq
    mov esi, NIC_IOVA
    mov ecx, 14
.invalid:
    mov rax, 0x3000000100000000
    stosq
    mov eax, esi
    stosq
    add esi, PAGE
    loop .invalid
    mov eax, 32+16+14*16
    call nic_acknowledge
    ; Retire user DMA arena + NIC MMIO mappings, even after successful reset.
    lea rsi, [guest_pts+(0x500000/PAGE)*8]
    lea rdi, [nic_ack+0x300]
    mov ecx, 14
    rep movsq
    lea rsi, [guest_pts+(NIC_USER/PAGE)*8]
    lea rdi, [nic_ack+0x380]
    mov ecx, 4
    rep movsq
    lea rdi, [guest_pts+(0x500000/PAGE)*8]
    xor eax, eax
    mov ecx, 14
    rep stosq
    lea rdi, [guest_pts+(NIC_USER/PAGE)*8]
    mov ecx, 4
    rep stosq
    mov qword [client_pd+3*8], 0
    mov rax, cr3
    mov cr3, rax
    mov qword [nic_phase], 4
    mov al, 'R'
    out 0xe9, al
    ret
