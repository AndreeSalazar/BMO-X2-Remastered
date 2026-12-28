; Q35, INTx via PIC, BSP, IF=0. Se conserva la ruta PCI del firmware.
; Inicializacion exclusiva del dominio. RAX/RCX/RDX y flags volatiles.
; No exponer el PIC a CPL3. Solo WAIT abre la ventana de interrupcion.
global device_irq
section .text
device_setup:
    cfg_select DEVICE + 0x3c
    in eax, dx
%ifdef INPUT_PAIR
    cmp ah, 1
    jne domain_stop
    cmp al, [irq_line]
%else
    cmp ax, 0x010a
%endif
    jne domain_stop
    mov al, 0xff
    out 0x21, al
    out 0xa1, al
    mov al, 0x11
    out 0x20, al
    out 0xa0, al
    mov al, 0x20
    out 0x21, al
    mov al, 0x28
    out 0xa1, al
    mov al, 4
    out 0x21, al
    mov al, 2
    out 0xa1, al
    mov al, 1
    out 0x21, al
    out 0xa1, al
    mov al, 0xff
    out 0x21, al
    out 0xa1, al
    mov dx, 0x4d1
    in al, dx
%ifdef INPUT_PAIR
    or al, [irq_bit]
%else
    or al, 4
%endif
    out dx, al
    mov al, 0xfb
    out 0x21, al

%ifndef INPUT_UNIFIED
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x80000001
    jb domain_stop
    mov eax, 0x80000001
    cpuid
    test edx, 1 << 11
    jz domain_stop
%endif
    mov ecx, 0xc0000081
    xor eax, eax
    mov edx, 8
    wrmsr
    mov ecx, 0xc0000082
%ifdef INPUT_PAIR
    lea rax, [pair_gate]
%else
    lea rax, [device_wait]
%endif
    mov rdx, rax
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    mov ecx, 0xc0000080
    rdmsr
    bts eax, 0
    wrmsr
    jmp domain_ready

%ifndef INPUT_PAIR
; SYSCALL WAIT(0), RDI=handle. Sin punteros, sin argumentos opcionales.
; RAX, RCX y R11 volatiles. Pila BSP 40 bytes, IF=0 salvo STI/HLT.
device_wait:
    mov r11, rsp
    lea rsp, [stack_top]
    cmp rcx, 0x403004
    jne domain_fault
    cmp r11, 0x402000
    jb domain_fault
    cmp r11, 0x402ff8
    ja domain_fault
    test rax, rax
    jnz domain_fault
    cmp rdi, DMA_TOKEN
    jne domain_fault
    cmp rdi, [domain_handle]
    jne domain_fault
    push 0x1b
    push r11
    push 2
    push 0x23
    push rcx
    ; Nivel persistente hasta el acuse de Rust. Evitar la carrera
    ; entre comprobar el anillo y dormir, incluso si INTx ya esta alto.
    mov al, 0xfb
    out 0xa1, al
    sti
    hlt
device_resume:
    cli
    xor eax, eax
    xor ecx, ecx
    xor r11d, r11d
    iretq

; IST3, marco de 40 bytes. Solo puede interrumpir el HLT de WAIT.
; El retorno de WAIT destruye RAX. No toca registros del controlador.
device_irq:
    cld
    lea rax, [device_resume]
    cmp [rsp], rax
    jne domain_fault
    cmp qword [rsp + 8], 8
    jne domain_fault
    mov al, 0xff
    out 0xa1, al
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    mov rax, [irq_count]
    add rax, 1
    mov [irq_count], rax
    iretq
%endif
