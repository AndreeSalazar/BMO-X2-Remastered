; Sonda 06. IF=0, sin IPI. Un solo prestamo de supervisor, sin reciclaje.
; R8D es el LAPIC validado, R9 su puesto y R15 la raiz original del BSP.
global retire_probe
retire_probe:
open_local:
%ifdef CPU_REVOKE
    test r8d, r8d
    jz observe_b
    mov ecx, 0x800000
.wait_map:
    cmp byte [reason], 0
    je .identify
    pause
    loop .wait_map
    jmp terminal
.identify:
    invlpg [loan]
    mov eax, [loan]
    cmp eax, [models+12]
%else
    cmp dword [loan], 0x600d
%endif
    jne fault
    mov dword [r9+ACK], 1
    lock bts [ready], r8d
    jc fault
    mov ecx, POLLS
    test r8d, r8d
%ifdef CPU_ACTIVE
    jz .collect
    cmp r8d, 2
    jbe task_start
    jmp .wait
%else
    jnz .wait
%endif
.collect:
    cmp dword [ready], 0xfff
%ifdef CPU_ACTIVE
    je task_check
%else
    je .remove
%endif
    pause
    loop .collect
    jmp timeout
.remove:
    ; Solo el BSP retira la hoja. El intercambio ordena la publicacion.
    xor eax, eax
    xchg [pt+8*8], rax
    mov dword [rounds], 1
%ifdef CPU_ACTIVE
    mov dword [abs H+16*PAGE+8], 1
%endif
.wait:
    cmp dword [rounds], 1
    je .reload
    pause
    loop .wait
    jmp timeout
.reload:
    mov rax, cr3
    mov cr3, rax
    mov dword [r9+CMD], 1
.read:
    mov eax, [loan]
    jmp fault

; IST1. Exigir lectura de supervisor no presente en la instruccion exacta.
; No se vuelve al marco. Un acceso que conserve la traduccion falla el banco.
confirm_fault:
    cmp qword [rsp], 0
    jne fault
    cmp qword [rsp+8], open_local.read
    jne fault
    cmp qword [rsp+16], 8
    jne fault
    mov rax, cr2
    lea rdx, [loan]
    cmp rax, rdx
    jne fault
    cmp dword [r9+CMD], 1
    jne fault
    cmp dword [r9+ACK], 1
    jne fault
    cmp qword [pt+8*8], 0
    jne fault
.accept:
    mov dword [r9+ACK], 2
    lock inc dword [received]
    lock bts [done], r8d
    jc fault
    test r8d, r8d
    jnz terminal
    mov ecx, POLLS
.collect:
    cmp dword [done], 0xfff
    je .audit
    pause
    loop .collect
    jmp timeout
.audit:
    cmp dword [received], THREADS
    jne fault
    lea rsi, [slots]
    xor edi, edi
.next:
    cmp [rsi+ID], edi
    jne fault
    cmp dword [rsi+ACK], 2
    jne fault
    add rsi, TOP
    inc edi
    cmp edi, THREADS
    jne .next
%ifdef CPU_ACTIVE
    cmp dword [returned], 6
    jne fault
%endif
    mov byte [failure], 0
%ifdef CPU_REVOKE
    mov byte [stage], 9
    jmp close_map
%elifdef CPU_BRANCH
    jmp observe_b
%else
    mov byte [stage], 9
    jmp close_map
%endif
timeout:
    test r8d, r8d
    jnz terminal
    mov byte [failure], 0x60
    jmp close_map
fault:
    cli
    mov dword [r9+ACK], -2
    test r8d, r8d
    jnz terminal
    mov byte [failure], 0x50
close_map:
%ifdef CPU_REVOKE
    mov qword [pt+8*8], 0
    invlpg [loan]
%endif
%ifdef CPU_BRANCH
    mov qword [pt+13*8], 0
    invlpg [abs H+13*PAGE]
%endif
    mov cr3, r15
    jmp finish
terminal:
    hlt
    jmp terminal
%ifdef CPU_ACTIVE
%include "usb_b/active.inc"
%endif
