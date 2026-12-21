; Sonda 10. Dos tareas de un dominio sin derechos. Solo AP 1 y 2.
%define BOX (H+16*PAGE)
%define USER_BOX (H+15*PAGE)
task_start:
    ; No entregar registros del cargador a las tareas. R8/R9 son inmutables
    ; en el programa RX verificado. El retorno coteja el puesto con IST4.
    mov eax, [members]
    mov ebx, [masters]
    mov edx, [port_acs]
    mov edi, [models+12]
    xor ecx, ecx
    xor ebp, ebp
    xor esi, esi
    xor r10d, r10d
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
    xor r14d, r14d
    xor r15d, r15d
    push 51
    push USER_BOX+PAGE
    push 2
    push 43
    push monitor
    iretq

task_check:
    mov ecx, POLLS
.poll:
    cmp dword [abs BOX], 0
    je .pause
    cmp dword [abs BOX+4], 0
    jne .both
.pause:
    pause
    loop .poll
    jmp timeout
.both:
    mov eax, [masters]
    or eax, 0x10000
    cmp [abs BOX], eax
    jne fault
    mov eax, [models+12]
    cmp [abs BOX+4], eax
    jne fault
    cmp dword [abs BOX+8], 0
    jne fault
    mov dword [entered], 6
    jmp open_local.remove

task_return:
    ; Solo un retorno por puesto. Sin reanudar marcos del cliente.
    lea eax, [r8-1]
    cmp eax, 1
    ja terminal
    mov eax, r8d
    shl eax, 11
    lea r9, [rax+H+2*PAGE]
    lea rax, [r9+IRQ-40]
    cmp rsp, rax
    jne terminal
    cmp qword [rsp], monitor.stop
    jne terminal
    cmp qword [rsp+8], 43
    jne terminal
    test dword [rsp+16], 0x3700
    jnz terminal
    cmp qword [rsp+24], USER_BOX+PAGE
    jne terminal
    cmp qword [rsp+32], 51
    jne terminal
    cmp dword [rounds], 1
    jne terminal
    cmp qword [pt+64], 0
    jne terminal
    lock bts [returned], r8d
    jc terminal
    mov ax, 16
    mov ss, ax
    lea rsp, [r9+TOP]
    jmp open_local.reload

section .tasks progbits alloc exec nowrite align=1
monitor:
    cmp r8d, 1
    jne .identity
    cmp eax, 0x11b
    jne .reject
    and eax, ebx
    or eax, 0x10000
.signal:
    mov [abs USER_BOX], eax
    jmp .wait
.identity:
    cmp edx, edi
    jne .reject
    mov [abs USER_BOX+4], edx
.wait:
    mov ecx, 0x800000
.poll:
    cmp dword [abs USER_BOX+8], 1
    je .report
    pause
    loop .poll
.reject:
    ud2
.report:
    int 31
.stop:
    ud2
tasks_end:
section .text
