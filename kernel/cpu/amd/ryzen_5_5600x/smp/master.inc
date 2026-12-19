; BSP 0. R9 pagina propia. Solo AMD_LOCAL usa CALL tras instalar tablas. GPR volatiles.
; Publicacion unica por AP. El directorio de Limine queda prestado.
release:
    mov [r9+STACK_PTR], rsp
    lea rdx, [directory]
    lea rax, [ap_entry]
    mov ecx, 1
.next:
    mov rdi, [rdx+rcx*8]
.send:
    mov [rdi+16], rax
.skip:
    inc ecx
    cmp ecx, THREADS
    jb .next
%ifdef AMD_LOCAL
    jmp local_tables
master_ready:
%endif
    xor r12d, r12d
    mov r13d, READY
    jmp collect

; R12D generacion, R13D acuse esperado. Un emisor por buzon.
; Impares solo nucleos 1..5. Pares los once AP, incluido el hermano del BSP.
dispatch:
    inc r12d
%ifdef AMD_LOCAL
    call replace_window
%endif
    mov r13d, r12d
    lea rsi, [slots+PAGE]
    mov edi, 1
.next:
    mov eax, edi
    dec eax
    mov ah, ALL_AP
    test r12b, 1
    jz .pack
    mov ah, PRIMARY
    shr al, 1
    jc .pack
    mov al, 0xff
.pack:
    mov edx, r12d
    shl edx, 16
    or eax, edx
.issue:
    mov [rsi+COMMAND], eax
    add rsi, PAGE
    inc edi
    cmp edi, THREADS
    jb .next

; Esperar READY antes de la primera ronda. Leer datos solo tras el acuse.
; Comprobar por AP la suma de cada progresion con la formula cerrada.
collect:
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
%ifdef AMD_LOCAL
    mov edi, LIMIT
%else
    mov edi, POLLS
%endif
    xor r14d, r14d
    xor r15d, r15d
.wait:
    mov eax, [rsi+ACK]
    cmp eax, r13d
    je .ack
    cmp eax, FAILED
    je .invalid
%ifdef AMD_LOCAL
    call sleep_once
%else
    pause
%endif
    dec edi
    jnz .wait
    mov al, 'T'
    jmp publish
.ack:
    test r12d, r12d
    jz .advance
    movzx eax, byte [rsi+COMMAND]
    xor edx, edx
    xor ebx, ebx
    cmp al, 0xff
    je .check
    movzx ebp, byte [rsi+COMMAND+1]
    mov ebx, PRIMARY
    cmp ebp, ALL_AP
    je .formula
    mov ebx, ALL_AP
.formula:
    ; n * (32640 + 32768 * (2*rank + (n-1)*step)).
%ifdef AMD_LOCAL
    lea edx, [rbx-1]
    imul edx, ebp
    lea edx, [rdx+rax*2]
%else
    ; 5*11 = JOBS. (n-1)*step = JOBS-step para ambos repartos.
.sum_terms:
    lea edx, [rax+rax+JOBS]
    sub edx, ebp
%endif
    shl edx, 15
    add edx, 32640
    imul edx, ebx
.check:
    cmp edx, [rsi+SUM]
    jne .error
    cmp ebx, [rsi+COUNT]
    jne .error
    add r14d, edx
    add r15d, ebx
.advance:
    add rsi, PAGE
    dec ecx
    jnz .wait
    test r12d, r12d
    jz dispatch
    cmp r14d, TOTAL
    jne .error
    cmp r15d, JOBS
    jne .error
    mov [r9+r12*8+HISTORY-8], r14d
    mov [r9+r12*8+HISTORY-4], r15d
    mov [r9+ACK], r12d
    cmp r12d, ROUNDS
    jb dispatch
%ifdef AMD_LOCAL
    jmp revoke
%else
    mov al, 'M'
    jmp publish
%endif
.invalid:
    mov al, 'D'
    jmp publish
.error:
    mov al, 'E'
publish:
    mov [status], al
    out 0xe9, al
park:
    hlt
    jmp park
