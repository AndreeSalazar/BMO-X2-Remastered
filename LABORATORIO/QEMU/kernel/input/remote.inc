; Q35 fijo. Limine de confianza. Una ronda por arranque, sin rearmar AP.
; BSP publica raiz antes de ceder GOTO. No hay pila compartida.
remote_start:
    mov rsi, [mp_response]
    test rsi, rsi
    jz .bad
    cmp qword [rsi+8], 0
    jne .bad
    cmp qword [rsi+16], 12
    jne .bad
    mov rsi, [rsi+24]
    test rsi, rsi
    jz .bad
    mov [remote_root], r13
    mov ecx, 12
    xor edx, edx
    lea r8, [remote_ap]
.next:
    mov rdi, [rsi+rcx*8-8]
    test rdi, rdi
    jz .bad
    mov eax, [rdi+4]
    cmp eax, 12
    jae .bad
    bts edx, eax
    jc .bad
    test eax, eax
    jz .skip
    xor eax, eax
    lock cmpxchg [rdi+16], r8
    jne .bad
.skip:
    loop .next
    lock or byte [remote_ready], 1
    mov ecx, 0x1000000
.wait:
    pause
    cmp dword [remote_ready], 0xfff
    je publish_domain
    loop .wait
.bad:
    jmp domain_stop

remote_ap:
    cli
    cld
    mov eax, 1
    cpuid
    shr ebx, 24
    jz .halt
    cmp ebx, 12
    jae .halt
    cmp ebx, [rdi+4]
    jne .halt
    mov rax, cr0
    test eax, 0x10000
    jz .halt
    mov rax, cr4
    test eax, 0x21080
    jnz .halt
    mov rax, [remote_root]
    mov cr3, rax
    lock bts [remote_ready], ebx
    jc .halt
    mov ecx, 0x40000000
.wait:
    ; PAUSE cede en TCG. Limitar la frecuencia para no retrasar al driver.
    test cl, cl
    jnz .poll
    pause
.poll:
%ifdef INPUT_PROBE16
    test byte [remote_done+3], 0x80
    jnz .halt
%endif
    test byte [remote_done], 1
    jnz .flush
    loop .wait
.halt:
    hlt
    jmp .halt
.flush:
%ifdef INPUT_PROBE16
    ; No acusar si desaparecio nuestra identidad o queda una hoja de usuario.
    bt [remote_ready], ebx
    jnc .halt
    lea rdi, [client_pt]
    xor eax, eax
    mov ecx, 9
%else
    lea rdi, [client_pt+24]
    xor eax, eax
    mov ecx, 6
%endif
    repe scasq
    jne .halt
    mov rax, cr3
    mov cr3, rax
.ack:
    lock bts [remote_done], ebx
    jmp .halt

; El bit cero inicia la retirada solo tras CR3 local. Los AP quedan
; detenidos para siempre. La segunda generacion solo pertenece al BSP.
remote_close:
    lea rdi, [remote_done]
%ifdef INPUT_PROBE16
    ; Una sola ronda. Incluso un sello anterior bloquea el cierre.
    xor eax, eax
    mov edx, 1
    lock cmpxchg [rdi], edx
    jne .abort
    mov ecx, 0x100000
.wait:
    pause
    cmp dword [rdi], 0xfff
    je .complete
    loop .wait
.abort:
    lock bts dword [rdi], 31
    jmp domain_stop
.complete:
    cmp dword [remote_ready], 0xfff
    jne .abort
    cmp qword [dma_receipt], 64
    jne .abort
    cmp byte [closed], 1
    jne .abort
.seal:
    or byte [rdi+1], 0x10
    jmp reset_only
%else
    cmp dword [rdi], 0x1fff
    je ledger_close
    xor eax, eax
    push byte 1
    pop rdx
    lock cmpxchg [rdi], edx
    jne domain_stop
    mov ecx, 0x1000000
.wait:
    pause
    cmp dword [rdi], 0xfff
    je .seal
    loop .wait
    jmp domain_stop
.seal:
    or byte [rdi+1], 0x10
    jmp ledger_close
%endif
