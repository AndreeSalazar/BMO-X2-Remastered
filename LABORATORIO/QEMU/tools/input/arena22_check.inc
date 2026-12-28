; Q35 laboratory only. External Limine arena; no MMIO or PCI writes.
; R9/R10 memory map, R11 HHDM, R12 RID, R13 root, R14 ELF PA, R15 SPA limit.
; Preserve all six registers. Called before the first Command write.
section .text
arena22_check:
    mov rax,[module_response]
    test rax,rax
    jz .bad
    cmp qword [rax+8],1
    jne .bad
    mov rdx,[rax+16]
    test rdx,rdx
    jz .bad
    mov rax,[rdx]
    test rax,rax
    jz .bad
    cmp qword [rax+16],0x200000
    jne .bad
    mov rsi,[rax+8]
    mov rbx,rsi
    sub rbx,r11
    jc .bad
    test rbx,rbx
    jz .bad
    test bx,0xfff
    jnz .bad
    mov r8,rbx
    add r8,0x200000
    jc .bad
    cmp r8,r15
    ja .bad
    mov rax,rsi
    add rax,0x200000
    jc .bad
    cmp r8,r14
    jbe .separate
    lea rax,[r14+INPUT_FRAMES*PAGE]
    cmp rbx,rax
    jb .bad
.separate:
    xor edi,edi
.map:
    cmp rdi,r9
    jae .bad
    mov rdx,[r10+rdi*8]
    inc edi
    cmp rbx,[rdx]
    jb .bad
    mov rax,[rdx]
    add rax,[rdx+8]
    cmp r8,rax
    ja .map
    cmp qword [rdx+16],6
    jne .bad
    mov ecx,65536
.bytes:
    cmp qword [rsi],1
    jne .bad
    mov rax,[rsi+8]
    or rax,[rsi+16]
    or rax,[rsi+24]
    jnz .bad
    add rsi,32
    loop .bytes
    mov [arena22_pa],rbx
    ret
.bad:
    mov al,'V'
    out 0xe9,al
    jmp domain_stop
arena22_end:

