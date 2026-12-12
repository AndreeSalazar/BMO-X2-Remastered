; IF=DF=0, DL=vector, RAX=RIP, RCX=error o cero, RSI=0.
; Solo excepciones de B mientras A espera. RSP0 esta 1536 bytes
; debajo del extremo BSP. No escribir ni apilar sobre el contexto A.
; Conservar registros de diagnostico. Se alteran RDI y flags.
section .text
sender_exception:
    cmp dl, 0                     ; #DE, #UD, #MF, #XM sin codigo.
    je .no_error
    cmp dl, 6
    je .no_error
    cmp dl, 16
    je .no_error
    cmp dl, 19
    je .no_error
    cmp dl, 12                    ; #SS, #AC, #GP con codigo.
    je .error
    cmp dl, 17
    je .error
    cmp dl, 13
    jne .fatal
.error:
    lea rdi, [stack_top - 1536 - 48]
    jmp .check
.no_error:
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

; Sin pila. IF=0, IDT ya instalada y perfil FX validado. RAX y flags
; volatiles. NE dirige errores x87 al vector 16. AM permite #AC solo
; cuando el propio cliente CPL3 activa AC en RFLAGS.
enable_user_faults:
    mov rax, cr0
    or rax, (1 << 5) | (1 << 18)
    mov cr0, rax
    jmp domain_launch

; Marco de RSP0 al cambiar de privilegio. Mismo diario que #UD/#GP.
; Clobbers RAX, RCX, RDX, RSI y flags. No ejecutar x87 ni SIMD aqui.
global early_de_handler, early_ss_handler, early_mf_handler
global early_ac_handler, early_xm_handler
early_de_handler:
    mov edx, 0x4500                 ; E
    jmp short fault_plain
early_mf_handler:
    mov edx, 0x4d10                 ; M
    jmp short fault_plain
early_xm_handler:
    mov edx, 0x5813                 ; X
fault_plain:
    xor ecx, ecx
    xor esi, esi
    mov rax, [rsp]
    jmp early_fault_stop
early_ss_handler:
    mov edx, 0x530c                 ; S
    jmp short fault_error
early_ac_handler:
    mov edx, 0x4111                 ; A
fault_error:
    xor esi, esi
    mov rcx, [rsp]
    mov rax, [rsp + 8]
    jmp early_fault_stop
