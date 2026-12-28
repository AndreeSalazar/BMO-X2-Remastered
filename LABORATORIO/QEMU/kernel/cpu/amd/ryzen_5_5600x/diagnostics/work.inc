; El BSP cede la entrada a once AP tras completar el directorio.
; Una escritura alineada de 64 bits por AP. No reciclar la entrega.
; R8D LAPIC y R9 pagina propia. Temporales RAX..RDX, RSI, RDI y flags.
release:
    lea rdx, [directory]
    lea rax, [ap_entry]
    xor ecx, ecx
.next:
    cmp ecx, r8d
    je .skip
    mov rdi, [rdx+rcx*8]
.send:
    mov [rdi+16], rax
.skip:
    inc ecx
    cmp ecx, THREADS
    jb .next

; Doce progresiones disjuntas de 4096 enteros. Sin memoria compartida
; mutable durante la suma. Publicar al final con store alineado en WB.
partition:
    mov eax, r8d
    xor edx, edx
    mov ecx, 4096
.sum:
    add edx, eax
    add eax, THREADS
    loop .sum
    mov [r9+20], edx
    mov [r9+24], rsp
    mov dword [r9], 1
    cmp r8d, [leader]
    jne park
    lea rsi, [slots]
    mov ecx, THREADS
    mov edi, 0x100000
    mov edx, THREADS*4095*2048
.wait:
    cmp dword [rsi], 1
    je .ready
    pause
    dec edi
    jnz .wait
    mov al, 'T'
    jmp publish
.ready:
    cmp [rsi+20], edx
    jne .error
    add edx, 4096
    add rsi, PAGE
    loop .wait
    mov al, 'S'
    jmp publish
.error:
    mov al, 'E'
publish:
    mov [status], al
    out 0xe9, al
park:
    hlt
    jmp park
