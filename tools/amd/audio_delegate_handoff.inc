; El marco PCM se entrega a otro CR3 solo tras revocar las dos rutas.
%define PEER_TOKEN 0x30002
%define PEER_WORD 0x4c4f414e5f424d4f
section .text.handoff progbits alloc exec nowrite align=1
handoff_drop:
    mov qword [wait_u_pt+32], 0
    mov rax, cr3
    mov cr3, rax
    mov byte [handoff_phase], 1
    ret

handoff_measure:
    cmp rdi, AUDIO_TOKEN
    jne ring3_gate.old
    cmp eax, 1
    jne fail
    cmp byte [handoff_read], 0
    jne fail
    mov [handoff_sum], rdx
    inc byte [handoff_read]
    xor eax, eax
    xor edx, edx
    jmp ring3_gate.return

handoff_enter:
    cmp byte [handoff_phase], 1
    jne fail
    cmp byte [handoff_read], 1
    jne fail
    cmp dword [r14+108], 0x400
    jne fail
    cmp qword [audio_dma_ack], 0x400
    jne fail
    cmp qword [wait_u_pt+32], 0
    jne fail
    mov rax, cr4
    bt rax, 17 ; Sin PCID y sin PTE globales en este banco.
    jc fail
    ; El alias alto de supervisor solo puede escribir durante el borrado.
    extern handoff_pcm_pte
    lea r8, [rel handoff_pcm_pte]
    or qword [r8], 2
    lea rdi, [pcm]
    invlpg [rdi]
    xor eax, eax
    mov ecx, 512
    rep stosq
    and qword [r8], ~2
    lea rax, [pcm]
    invlpg [rax]
    connect handoff_root,511,wait_h_pdpt,3
    connect handoff_root,0,handoff_pdpt,7
    connect handoff_pdpt,0,handoff_pd,7
    connect handoff_pd,2,handoff_pt,7
    connect handoff_pt,0,handoff_peer_code,5
    connect handoff_pt,2,handoff_stack,7
    bts qword [handoff_pt+16], 63
    connect handoff_pt,4,pcm,7
    bts qword [handoff_pt+32], 63
    lea rax, [handoff_root]
    sub rax, BASE_HI
    add rax, r15
    mov cr3, rax
    mov byte [handoff_phase], 2
    push r12
    push r13
    push r14
    push r15
    mov [wait_ksp], rsp
    push 0x1b
    push USER_STACK+4096-8
    push 2
    push 0x23
    push USER_CODE+16
    mov edi, PEER_TOKEN
    xor eax, eax
    xor ebx, ebx
    xor ecx, ecx
    xor edx, edx
    xor esi, esi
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

section .text.handoff_peer progbits alloc exec nowrite align=1
handoff_peer_gate:
    cmp rdi, PEER_TOKEN
    jne .stale
    cmp rax, 1
    jne fail
    cmp rsi, 3
    jne fail
    mov rax, PEER_WORD
    cmp rdx, rax
    jne fail
    cmp [pcm+4096-8], rax
    jne fail
    cmp byte [handoff_stale], 1
    jne fail
    mov byte [handoff_phase], 3
    mov byte [r14+24], 1
    mov al, 'A'
    jmp stop
.stale:
    cmp rdi, AUDIO_TOKEN+1
    jne fail
    inc byte [handoff_stale]
    xor edx, edx
    mov rax, -2
    jmp ring3_gate.return

section .handoff_state nobits alloc noexec write align=4096
handoff_root: resb 4096
handoff_pdpt: resb 4096
handoff_pd: resb 4096
handoff_pt: resb 4096
handoff_stack: resb 4096
handoff_sum: resq 1
handoff_read: resb 1
handoff_phase: resb 1
handoff_stale: resb 1
