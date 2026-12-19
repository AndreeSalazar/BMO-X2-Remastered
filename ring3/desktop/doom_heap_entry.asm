; ABI del perfil display. Este codigo es del cliente CPL3.
bits 64
default rel
section .entry progbits alloc exec nowrite align=1
global start
extern heap_probe
start:
    push rdi
    push rdx
    mov rdi,rsi
    mov rsi,rdx
    mov rdx,rcx
    call heap_probe
    pop rsi
    pop rdi
    mov edx,eax
    mov eax,1
    syscall
    ud2
