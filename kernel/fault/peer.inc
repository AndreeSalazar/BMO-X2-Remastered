; Perfil cerrado de prueba. IF=DF=0, sin memoria nueva en la pila BSP.
; La variante 2 inicia B en la lectura de supervisor del cliente verificado.
section .text
select_sender:
    cmp byte [spin_probe], 2
    jne clear_client
    pop rax
    push 0x400203
    jmp clear_client

; Solo #PF de CPL3 sobre IST1. El diario del primer fallo sobrevive al segundo.
; B pierde el permiso de envio y la espera de A se cancela con denied.
route_fault:
    cmp byte [client_index], 1
    jne .receiver
    cmp byte [peer_phase], 1
    jne early_fault_stop.marker
    mov [peer_fault_rip], rax
    mov [peer_fault_error], rcx
    mov [peer_fault_address], rsi
    mov al, 0xff
    out 0x21, al
    mov byte [send_grant + Grant.rights], 0
    mov byte [receive_grant + Grant.rights], 0
    mov byte [peer_phase], 5
    jmp return_receiver
.receiver:
    cmp byte [peer_phase], 5
    jne finish_receiver
    mov byte [local_grant + Grant.rights], 0
    jmp early_fault_stop.marker

; Solo A tiene el marco suspendido. Sin senal, signal_ticks sigue a cero.
route_restore:
    cmp byte [peer_phase], 5
    jne restore_peer
    mov rax, -2
    xor edx, edx
    jmp restore_peer

section .peer_log progbits alloc write align=8
peer_fault_rip: dq 0
peer_fault_error: dq 0
peer_fault_address: dq 0
