; R9 local y R11 par ya verificados. Solo RAX,RCX,RDX,R11 volatiles.
; IF=0. Un productor por pagina. Cada celda contiene dato y token emisor.
; Para enviar g+2 hay que haber recibido g+1. El par tuvo que leer g
; para publicar g+1. Por ello puede reutilizarse la paridad de g.
send_word:
    cmp byte [r9+PHASE], 0
    jne denied
    test byte [r9+EVENT], 2
    jnz cancelled
    mov ecx, [r9+GENERATION]
    and ecx, 1
    shl ecx, 4
    mov [r9+rcx+MAIL], rdx
    mov [r9+rcx+MAIL+8], rdi
    mov byte [r9+PHASE], 1
.publish:
    ; Bits 3..31 cuentan envios. Conservar registro y baja atomicos.
    lock add dword [r11+EVENT], 8
    call notify_peer
    xor edx, edx
    jmp ok

take_word:
    mov ecx, [r9+GENERATION]
    and ecx, 1
    shl ecx, 4
    mov rax, rdi
    xor eax, 6
.stamp:
    cmp [r11+rcx+MAIL+8], rax
    jne unexpected
    mov rdx, [r11+rcx+MAIL]
    mov eax, [r9+EVENT]
    shr eax, 3
    inc dword [r9+GENERATION]
    cmp eax, [r9+GENERATION]
    je .next
    inc dword [r9+AHEAD]
.next:
    cmp dword [r9+GENERATION], MESSAGES
    je .last
    lea rax, [rdi+256]
    mov [r9+TOKEN], rax
    mov byte [r9+PHASE], 0
    jmp ok
.last:
    mov qword [r9+TOKEN], 0
    mov byte [r9+PHASE], 3
    jmp ok
