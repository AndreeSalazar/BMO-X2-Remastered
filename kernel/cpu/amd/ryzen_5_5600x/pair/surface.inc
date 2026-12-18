; Solo Q35. Token dedicado por proceso y apertura. IF=DF=0.
; R9 pertenece al supervisor. Solo RAX, RCX, RDX y R11 son volatiles.
; 8 B de pila al recargar la raiz local. Sin direcciones del cliente.
surface_gate:
    cmp eax, 1
    jne denied
    test rdx, rdx
    jnz invalid
    cmp byte [r9+PHASE], 0
    jne denied
    test byte [r9+EVENT], 2
    jnz denied
    mov ecx, [r9+TAG]
    lea r11, [low_a+SURFACE_PTE]
    cmp ecx, 2
    je .owner
    cmp ecx, 4
    jne unexpected
    lea r11, [low_b+SURFACE_PTE]
.owner:
    ; Solo el titular asignado al abrir recibe escritura.
    cmp dword [slots+EPOCH], 0
    je .role
    xor ecx, 6
.role:
    cmp ecx, 2
    jne .reader
    cmp dword [r9+GENERATION], 0
    jne denied
    cmp rsi, 6
    je .seal
    cmp rsi, 5
    jne denied
    cmp byte [slots+SURFACE_SEAL], 0
    jne denied
    mov eax, 7
    jmp .map
.reader:
    cmp rsi, 7
    jne denied
    cmp dword [r9+GENERATION], 1
    jne denied
    cmp byte [slots+SURFACE_SEAL], 1
    jne denied
    mov eax, 5
.map:
    cmp qword [r11], 0
    jne denied
    add rax, [root_pa]
    add rax, 15*PAGE
    bts rax, 63
    mov [r11], rax
    call reload_space
    jmp ok
.seal:
    cmp qword [r11], 0
    je denied
    mov qword [r11], 0
    call reload_space
    mov dword [r9+SURFACE_KEY], 0
    mov byte [slots+SURFACE_SEAL], 1
    jmp ok

; Solo BSP. Antes del lanzamiento o despues de los doce acuses TLB.
; Alias supervisor RW NX fijo, una pagina. Preservar DL para la barrera.
surface_wipe:
    cmp qword [low_a+SURFACE_PTE], 0
    jne unexpected
    cmp qword [low_b+SURFACE_PTE], 0
    jne unexpected
    xor eax, eax
    mov [slots+SURFACE_SEAL], al
    mov rdi, SURFACE_ALIAS
    mov ecx, PAGE/8
    rep stosq
    ret
