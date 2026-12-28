; Ring 3 only. One stack slice per AP inside the same trusted mailbox page.
; Restore the original RSP before INT31. No PCI, MMIO, IRQ or DMA rights.
extern bmo_observe
section .tasks progbits alloc exec nowrite align=1
monitor:
    lea ecx,[r8-1]
    cmp ecx,1
    ja .reject
    mov ecx,edi
    mov edi,eax
    mov esi,ebx
    mov r12,r8
    mov r13,r9
    mov r14,r8
    shl r14,8
    sub rsp,r14
    mov r9d,r10d
    call bmo_observe
    mov qword [rsp-8],0
    add rsp,r14
    mov r8,r12
    mov r9,r13
    test eax,eax
    jz .reject
    cmp r8d,1
    jne .identity
.signal:
    mov [abs USER_BOX],eax
    jmp .wait
.identity:
    mov edx,eax
    shr rax,32
    mov [abs USER_BOX+12],eax
    mov [abs USER_BOX+4],edx
.wait:
    mov ecx,0x800000
.poll:
    cmp dword [abs USER_BOX+8],1
    je .report
    pause
    loop .poll
.reject:
    ud2
.report:
    int 31
.stop:
    ud2
section .text
