; Estado supervisor. Cada CPU escribe una vez cada acuse numerado.
; IF=0, R8D LAPIC y R9/R10 fijos. sleep_once conserva salvo RAX.
rendezvous:
    mov byte [r9+LAUNCH], 1
    test r8d, r8d
    jz master
    mov edi, 2048
.start:
    cmp byte [slots+LAUNCH], 2
    je .ready
    call sleep_once
    dec edi
    jnz .start
    jmp unexpected
.ready:
    cmp r8d, 2
%ifdef AMD_BOARD
    jne .other
    ; Dejar al LAPIC 4 bloquearse antes del primer envio del 2.
.delay:
    cmp dword [slots+4*PAGE+BLOCKS], 0
    jne start_service
    cmp dword [slots+4*PAGE+ACK], 0
    jne start_service
    call sleep_once
    dec edi
    jnz .delay
    jmp timeout
.other:
%else
    je start_service
%endif
    cmp r8d, 4
    je start_service
    mov edi, 2048
.wait:
    cmp byte [slots+FLUSH], 1
    je .flush
    call sleep_once
    dec edi
    jnz .wait
    jmp unexpected
.flush:
    call reload_space
    mov al, 1
    jmp joined.save
joined:
    mov al, 1
.save:
    mov [r9+RELOADED], al
    mov edi, 2048
.hold:
    cmp byte [slots+FLUSH], 2
    je .last
    cmp byte [slots+LAUNCH], 3
    jne .idle
    cmp r8d, 2
    je .again
    cmp r8d, 4
    je .again
.idle:
    call sleep_once
    dec edi
    jnz .hold
    jmp timeout
.again:
    ; IF=0, RSP en la cima. Borrar tambien el rastro del reposo.
    xor eax, eax
    lea rdi, [r9+FX_B+512]
    mov ecx, (TOP-FX_B-512)/8
    rep stosq
    mov edi, 2048
    jmp rendezvous.ready
.last:
    call reload_space
    lea rdi, [r9+FX_B+512]
    mov ecx, (TOP-FX_B-512)/8
    xor eax, eax
    rep stosq
final_ack:
    mov byte [r9+RELOADED], 2
    jmp park
master:
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
    mov edi, LIMIT
.ready:
    cmp byte [rsi+LAUNCH], 1
    je .next
    call sleep_once
    dec edi
    jnz .ready
    jmp timeout
.next:
    add rsi, PAGE
    loop .ready
%ifdef AMD_BOARD
    mov byte [stage], 7
%else
%ifdef AMD_SURFACE
    call surface_wipe
%endif
    mov al, 'P'
    out 0xe9, al
%endif
    mov byte [slots+LAUNCH], 2
await_pair:
    mov edi, 1024
.done:
    cmp dword [slots+2*PAGE+ACK], 0
    je .later
    cmp dword [slots+4*PAGE+ACK], 0
    jne flush_all
.later:
    call sleep_once
    dec edi
    jnz .done
timeout:
    mov al, 'T'
    jmp publish
flush_all:
    inc byte [slots+FLUSH]
    call reload_space
    mov dl, [slots+FLUSH]
    mov [r9+RELOADED], dl
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
    mov edi, LIMIT
.wait:
    cmp byte [rsi+RELOADED], dl
    je .next
    call sleep_once
    dec edi
    jnz .wait
    jmp timeout
.next:
    add rsi, PAGE
    loop .wait
    cmp dl, 1
    jne .wipe
%ifdef AMD_RESIDENT
    ; Solo la primera retirada puede recibir otra concesion.
    jmp check_retired
%else
    cmp dword [slots+2*PAGE+ACK], 1
    jne flush_all
    cmp dword [slots+4*PAGE+ACK], 1
    jne flush_all
%endif
.wipe:
    xor eax, eax
%ifdef AMD_RESIDENT
    wipe_owned stack_a, 1024
    wipe_owned mail_a, 4
    wipe_owned mail_b, 4
%ifdef AMD_SURFACE
    call surface_wipe
%endif
%else
    lea rdi, [stack_a]
    mov ecx, 2*PAGE/8
    rep stosq
    lea rdi, [slots+2*PAGE+MAIL]
    mov ecx, 4
    rep stosq
    lea rdi, [slots+4*PAGE+MAIL]
    mov ecx, 4
    rep stosq
%endif
    cmp dl, 1
    je reopen
%ifndef AMD_BOARD
    mov dword [abs HPET+0x140], 0
%endif
    mov al, 'D'
    cmp dword [slots+2*PAGE+ACK], 1
    jne .finish
    cmp dword [slots+4*PAGE+ACK], 1
    jne .finish
    mov al, 'R'
.finish:
    jmp publish

%include "cpu/amd/ryzen_5_5600x/pair/reopen.inc"
