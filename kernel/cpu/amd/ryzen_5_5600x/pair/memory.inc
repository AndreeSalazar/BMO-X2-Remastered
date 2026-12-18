; Solo BSP antes de enviar AP. RBX base fisica. IF=DF=0, sin pila.
; Dos raices con una rama alta supervisora y ramas bajas independientes.
pair_map:
    lea rax, [rbx+25*PAGE+3]
    bts rax, 63
    mov [pt+25*8], rax
    add rax, PAGE
    mov [pt+26*8], rax
%ifdef AMD_SURFACE
    add rax, 2*PAGE
    mov [pt+30*8], rax
%endif
    lea rax, [rbx+27*PAGE+1]
    mov [pt+27*8], rax
    mov rax, 0x80000000fee0001b
    mov [pt+28*8], rax
    mov rax, 0x80000000fed0001b
    mov [pt+29*8], rax
    mov rax, [root+511*8]
    mov [root_b+511*8], rax
    lea rdi, [root]
    lea rsi, [low_a]
    lea rax, [rbx+17*PAGE+7]
    lea rdx, [rbx+25*PAGE+7]
    bts rdx, 63
    mov ecx, 2
.space:
    mov [rdi], rax
    add rax, PAGE
    mov [rsi], rax
    add rax, PAGE
    mov [rsi+PAGE+16], rax
    lea rbp, [rbx+24*PAGE+5]
    mov [rsi+2*PAGE], rbp
    mov [rsi+2*PAGE+16], rdx
    lea rdi, [root_b]
    lea rsi, [low_b]
    add rax, 2*PAGE
    add rdx, PAGE
    loop .space
    mov al, 0xff
    out 0xa1, al
    out 0x21, al
release:
    lea rdx, [directory]
    lea rax, [ap_entry]
    mov ecx, 1
.next:
    mov rdi, [rdx+rcx*8]
.send:
%ifdef AMD_BOARD
    cmp [rdi+4], ecx
    jne unexpected
    mov rsi, rax
    xor eax, eax
    lock cmpxchg [rdi+16], rsi
    jne unexpected
    mov rax, rsi
%else
    mov [rdi+16], rax
%endif
    inc ecx
    cmp ecx, THREADS
    jb .next
    jmp local_tables

; IF=0. El llamante conserva su raiz. RAX volatil, 8 B de retorno.
reload_space:
    mov rax, cr3
    mov cr3, rax
    ret

; BSP, IF=0. Las cuatro hojas deben seguir ausentes tras doce recargas.
; RX compartida de solo lectura y dos pilas privadas ya borradas.
remap_pair:
    lea rdi, [low_a+2*PAGE]
    lea rsi, [low_b+2*PAGE]
    mov rax, [rdi]
    or rax, [rdi+16]
    or rax, [rsi]
    or rax, [rsi+16]
    jnz unexpected
    mov rax, [root_pa]
    add rax, 11*PAGE+5
    mov [rdi], rax
    mov [rsi], rax
    add rax, PAGE+2
    bts rax, 63
    mov [rdi+16], rax
    add rax, PAGE
    mov [rsi+16], rax
    jmp release_second
