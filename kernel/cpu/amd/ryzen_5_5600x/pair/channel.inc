; Solo politica escalar. R9 supervisor queda fijo. RAX,RDX,RCX,R11 volatiles.
; Un emisor por buzon. No hay segunda generacion en esta imagen.
channel:
    cmp rax, 1
    ja unknown
    cmp dword [r9+ACCESS], 0x01030001
    jne denied
    test rdi, rdi
    jz denied
    cmp rdi, [r9+TOKEN]
    jne finish_gate
    mov ecx, [r9+TAG]
    add ecx, 0x10000
    cmp rdi, rcx
    jne denied
    cmp ecx, 0x10002
    je .right
    lea r11, [slots+2*PAGE]
    jmp .peer
.right:
    lea r11, [slots+4*PAGE]
.peer:
    test eax, eax
    jz wait_event
    cmp rsi, 1
    je send_word
    cmp rsi, 2
    jne invalid
    test rdx, rdx
    jnz invalid
    cmp byte [r9+PHASE], 2
    jne denied
    mov rdx, [r11+PAYLOAD]
    mov qword [r9+TOKEN], 0
    mov byte [r9+PHASE], 3
    jmp ok
wait_event:
    or rdx, rsi
    jnz invalid
    cmp byte [r9+PHASE], 1
    jne denied
    cmp dword [r11+ACK], FAILED
    je cancelled
    cmp byte [r11+PHASE], 1
    jb pending
    cmp dword [r9+SLICES], 0
    je pending
    cmp dword [r11+SLICES], 0
    je pending
    mov byte [r9+PHASE], 2
    mov edx, 1
    jmp ok
send_word:
    cmp byte [r9+PHASE], 0
    jne denied
    mov [r9+PAYLOAD], rdx
    mov byte [r9+PHASE], 1
    xor edx, edx
ok:
    xor eax, eax
    jmp reply
finish_gate:
    mov ecx, [r9+TAG]
    add ecx, 0x20000
    cmp rdi, rcx
    jne denied
    cmp rdi, [r9+FINISH]
    jne denied
    cmp eax, 1
    jne denied
    cmp rsi, 3
    jne invalid
    cmp byte [r9+PHASE], 3
    je .save
    cmp byte [r9+PHASE], 4
    jne denied
.save:
    mov [r9+PROOF], rdx
    jmp completed
cancelled:
    ; Un extremo retirado cancela WAIT. El superviviente conserva FINISH.
    mov qword [r9+TOKEN], 0
    mov byte [r9+PHASE], 4
    jmp denied
pending:
    mov rax, -4
    jmp error
unknown:
    mov rax, -1
    jmp refused
denied:
    mov rax, -2
    jmp refused
invalid:
    mov rax, -3
refused:
    inc dword [r9+REJECTS]
error:
    xor edx, edx
    jmp reply
