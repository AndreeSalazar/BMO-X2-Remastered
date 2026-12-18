; Solo politica escalar. R9 supervisor queda fijo. RAX,RDX,RCX,R11 volatiles.
; El token activo incluye generacion, clase y LAPIC del dueno.
channel:
    cmp rax, 1
    ja unknown
    cmp dword [r9+ACCESS], 0x01030001
    jne denied
    test rdi, rdi
    jz denied
%ifdef AMD_SURFACE
    mov ecx, [r9+SURFACE_KEY]
    cmp rdi, rcx
    je surface_gate
%endif
    cmp rdi, [r9+TOKEN]
    jne finish_gate
    mov ecx, [r9+GENERATION]
    cmp ecx, MESSAGES
    jae denied
    shl ecx, 8
    add ecx, [r9+TAG]
    add ecx, 0x10000
    add ecx, [slots+EPOCH]
    cmp rdi, rcx
    jne denied
    cmp cl, 2
    je .right
    lea r11, [slots+2*PAGE]
    jmp .peer
.right:
    lea r11, [slots+4*PAGE]
.peer:
    test eax, eax
    jz wait_event
%ifdef AMD_RESIDENT
    cmp rsi, 4
    je cancel_self
%endif
    cmp rsi, 1
    je send_word
    cmp rsi, 2
    jne invalid
    test rdx, rdx
    jnz invalid
    cmp byte [r9+PHASE], 2
    jne denied
    jmp take_word
%ifdef AMD_RESIDENT
; La puerta ya comprobo selector, titular, tipo y generacion del canal.
cancel_self:
    test rdx, rdx
    jnz invalid
    cmp byte [r9+PHASE], 0
    jne denied
    mov eax, CANCEL_CODE
    jmp retire_bad
%endif
wait_event:
    test rdx, rdx
    jnz invalid
    cmp rsi, 25000000
    ja invalid
    cmp byte [r9+PHASE], 1
    jne denied
%ifdef AMD_BOARD
    mov ecx, [abs REF]
    mov [r9+WAIT_START], rcx
    mov [r9+WAIT_END], rsi       ; En 04B guarda la duracion.
%else
    mov rcx, [abs REF]
    mov [r9+WAIT_START], rcx
    add rcx, rsi
    mov [r9+WAIT_END], rcx
%endif
    ; El registro atomico conserva el contador publicado y la baja.
    lock bts dword [r9+EVENT], 2
wait_check:
%ifdef AMD_BOARD
    mov ecx, [abs REF]
%else
    mov rcx, [abs REF]
%endif
    mov eax, ecx
    sub eax, [r9+WAIT_START]
    mov [r9+WAIT_TICKS], eax
%ifdef AMD_BOARD
    sub ecx, [r9+ENTERED]
    cmp ecx, 50000000
%else
    cmp rcx, [r9+UNTIL]
%endif
    jae expired
    mov eax, [r9+EVENT]
    test al, 2
    jnz cancelled
    mov edx, eax
    and edx, 7
    cmp edx, 4
    jne unexpected
    mov edx, eax
    shr edx, 3
    sub edx, [r9+GENERATION]
    cmp edx, 2
    ja unexpected
    test edx, edx
    jnz .claim
%ifdef AMD_BOARD
    mov ecx, [r9+WAIT_TICKS]
    cmp ecx, [r9+WAIT_END]
%else
    cmp rcx, [r9+WAIT_END]
%endif
    jb wait_block
    ; Vencer solo si la misma generacion sigue pendiente.
    lea edx, [rax-4]
    lock cmpxchg [r9+EVENT], edx
    jne wait_check
    jmp pending
.claim:
    lea edx, [rax-4]
    lock cmpxchg [r9+EVENT], edx
    jne wait_check
delivered:
    mov byte [r9+PHASE], 2
    mov edx, 1
    jmp ok
ok:
    xor eax, eax
    jmp reply
finish_gate:
    mov ecx, [r9+TAG]
    add ecx, 0x20000
    add ecx, [slots+EPOCH]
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
    lock btr dword [r9+EVENT], 2
    mov qword [r9+TOKEN], 0
    mov byte [r9+PHASE], 4
    jmp denied
pending:
    inc dword [r9+TIMEOUTS]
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

%include "cpu/amd/ryzen_5_5600x/pair/mailbox.inc"
