; Huecos del perfil sin rondas MASTER ni retirada NMI. WB, palabra alineada.
; Solo en la sonda 04B se resta modulo 2^32. El limite es una
; duracion, nunca se compara un instante absoluto despues de una vuelta.
%macro check_session 2
%ifdef AMD_BOARD
    mov %2, [abs REF]
    sub %2, [r9+ENTERED]
    cmp %2, 50000000
%else
    mov %1, [abs REF]
    cmp %1, [r9+UNTIL]
%endif
    jae expired
%endmacro
%define EVENT 64
%define BLOCKS 68
%define WAIT_END 72
%define IPIS 80
%define SENT 92
%define GENERATION 112
%define AHEAD 116
%ifdef AMD_RESIDENT
%ifdef AMD_SURFACE
%define MESSAGES 2
%define SURFACE_KEY 84
%define SURFACE_SEAL 84
%define SURFACE_ALIAS (H+30*PAGE)
%define SURFACE_PTE (2*PAGE+32)
%else
%define MESSAGES 256
%endif
%else
%define MESSAGES 64
%endif
%define MAIL 480
%if MAIL < IDTR+10 || MAIL+32 > IDT || MESSAGES > 256
    %error "buzones o generaciones fuera de limites"
%endif
%define WAIT_TICKS 204
%define TIMEOUTS 208
%define WAIT_START 232
; Solo BSP. Bases disjuntas para dos tandas de 64 generaciones.
%define EPOCH 228
%define SECOND 0x40000
%define HISTORY_A CTX_A
%define HISTORY_B (HISTORY_A+128)
%if HISTORY_B+128 > TOP-96
    %error "historial sobre pila supervisora"
%endif
%ifdef AMD_SURFACE
%define USER_DEPTH 96
%else
%define USER_DEPTH 80
%endif
%define CALL_SP (0x402ff8-USER_DEPTH)
; Entrada en pila supervisora por LAPIC. Inicializar FX sin datos heredados.
%ifdef AMD_RESIDENT
%include "guards/resident.inc"
%endif
local_tests:
    mov r10, APIC
    mov word [r9+FX_B], 0x37f
    mov dword [r9+FX_B+24], 0x1f80
    fxrstor64 [r9+FX_B]
    jmp timer_open

; IST1 para fallos de usuario. Solo se retira al dueno local.
; No fiarse de ningun GPR de usuario. No hay retorno al marco de fallo.
local_pf:
    mov rdx, cr2
    mov eax, 14
    jmp fault_code
local_gp:
    mov eax, 13
fault_code:
    add rsp, 8
    jmp fault_frame
local_ud:
    mov eax, 6
fault_frame:
    cmp qword [rsp+8], 0x33
    jne unexpected
    mov r9, rsp
    and r9, -PAGE
    add r9, SLOT_BASE
    lea rcx, [r9+FAULT_TOP-40]
    cmp rcx, rsp
    jne unexpected
    mov r8d, [r9+TAG]
    mov r10, APIC
    cmp eax, 14
    jne retire_bad
    mov [r9+CR2_LOG], rdx
    jmp retire_bad
local_df:
unexpected:
    cli
    mov al, 'X'
    jmp publish
publish:
    ; Solo el primer resultado terminal puede llegar al banco.
%ifdef AMD_BOARD
    ; Solo el BSP dibuja. Un fallo en un AP nunca acredita exito.
    cld
    mov dl, al
    xor eax, eax
    lock cmpxchg byte [status], dl
    mov eax, 1
    cpuid
    shr ebx, 24
    jnz park
    mov rax, [old_root]
    mov cr3, rax
    jmp report
%else
    mov dl, al
    xor eax, eax
    lock cmpxchg byte [status], dl
    jne park
    mov al, dl
    out 0xe9, al
%endif
park:
    hlt
    jmp park
