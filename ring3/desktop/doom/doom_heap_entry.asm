; ABI del perfil display. Este codigo es del cliente CPL3.
bits 64
default rel
section .entry progbits alloc exec nowrite align=1
global start
%ifndef CLIENT_PROBE
    %define CLIENT_PROBE heap_probe
%endif
extern CLIENT_PROBE
start:
    push rdi
    push rdx
    mov rdi,rsi
    mov rsi,rdx
    mov rdx,rcx
    call CLIENT_PROBE
    pop rsi
    pop rdi
    mov edx,eax
    mov eax,1
    syscall
    ud2
