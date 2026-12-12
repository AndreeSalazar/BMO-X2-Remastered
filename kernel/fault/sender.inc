; IF=DF=0, DL=vector, RAX=RIP, RCX=error o cero, RSI=0.
; Solo #UD y #GP de B mientras A espera. RSP0 esta 1536 bytes
; debajo del extremo BSP. No escribir ni apilar sobre el contexto A.
; Conservar registros de diagnostico. Se alteran RDI y flags.
section .text
sender_exception:
    cmp dl, 6
    je .ud
    cmp dl, 13
    jne .fatal
    lea rdi, [stack_top - 1536 - 48]
    jmp .check
.ud:
    lea rdi, [stack_top - 1536 - 40]
.check:
    cmp rsp, rdi
    jne .fatal
    ; CS esta a la misma distancia de RSP0 en ambos marcos.
    cmp qword [stack_top - 1536 - 32], 0x23
    jne .fatal
    cmp byte [client_index], 1
    jne .fatal
    cmp byte [peer_phase], 1
    jne .fatal
    mov [sender_vector], dl
    jmp route_fault
.fatal:
    jmp early_fault_stop.marker
