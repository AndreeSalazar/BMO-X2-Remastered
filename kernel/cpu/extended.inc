; Perfil x87/MMX/SSE2. IF=DF=0, sin pila adicional. Antes de CPL3
; se destruyen RAX/RBX/RCX/RDX. Rechazar OSXSAVE, EM o TS activos.
; No usar SIMD en el kernel. Solo se restauran imagenes supervisoras.
section .text
init_fx:
    mov eax, 1
    cpuid
    and edx, 0x07000000
    cmp edx, 0x07000000
    jne stop_client
    mov rax, cr0
    test eax, 12
    jnz stop_client
    mov rax, cr4
    test eax, 1 << 18
    jnz stop_client
    or rax, (1 << 9) | (1 << 10)   ; OSFXSR y OSXMMEXCPT tras CPUID SSE.
    mov cr4, rax
    fxrstor64 [fx_receiver]
    jmp enable_user_faults

start_sender_fx:
    fxsave64 [fx_receiver]
    fxrstor64 [fx_sender]
    jmp arm_timer

restore_receiver_fx:
    fxsave64 [fx_sender]
    fxrstor64 [fx_receiver]
    jmp route_restore

restore_sender_fx:
    fxrstor64 [fx_sender]
    jmp resume_sender

section .fx progbits alloc write align=16
%macro clean_state 0
    dw 0x037f
    times 22 db 0
    dd 0x1f80
    times 484 db 0
%endmacro
fx_receiver: clean_state
fx_sender: clean_state
