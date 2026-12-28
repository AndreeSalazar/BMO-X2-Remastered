; RAX=selector, RDI=token, RSI=operacion o plazo, RDX=argumento.
; IF=DF=0, sin pila adicional. RCX y R11 volatiles. Ninguna escritura
; hasta validar la concesion. El contexto se obtiene solo del supervisor.
; El perfil cerrado compara los ocho bytes de metadatos, incluidos los
; cinco reservados. Un bit de mas invalida la entrada completa.
.resolve:
    cmp rax, 1
    ja .unknown
    ; RCX apunta a los metadatos del primer slot. Desplazamientos
    ; constantes, nunca se forma una direccion a partir de RDI.
    lea rcx, [local_grant + Grant.owner]
    cmp rdi, [rcx + Grant.token - Grant.owner]
    je .local
    test eax, eax
    jnz .sender
    cmp rdi, [rcx + Grant_size + Grant.token - Grant.owner]
    jne .reject
    cmp rdi, TOKEN_RECEIVE
    jne .reject
    cmp qword [rcx + Grant_size], META_RECEIVE
    jne .reject
    ; wait_peer exige contexto A y fase inicial.
    jmp wait_peer
.sender:
    cmp rdi, [rcx + 2*Grant_size + Grant.token - Grant.owner]
    jne .reject
    cmp rdi, TOKEN_SEND
    jne .reject
    cmp qword [rcx + 2*Grant_size], META_SEND
    jne .reject
    ; signal_peer exige contexto B, fase activa, SIGNAL y RDX=0.
    jmp signal_peer
.reject:
    jmp .denied
.local:
    cmp byte [client_index], 0
    jne .reject
    cmp rdi, TOKEN_LOCAL
    je .initial
    cmp rdi, TOKEN_LOCAL_WAIT
    jne .reject
    cmp qword [rcx], META_LOCAL_WAIT
    jne .reject
    test eax, eax
    jnz .reject
    jmp .args
.initial:
    cmp qword [rcx], META_LOCAL
    jne .reject
.args:
    test rdx, rdx
    jnz .invalid
    test eax, eax
    jz .wait
    cmp rsi, 1
    je .signal
    cmp rsi, 2
    jne .invalid
