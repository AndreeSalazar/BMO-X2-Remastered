; Un BSP, IF=0. APIC y HPET UC/RW/NX. Preserva R13/R14 y pila.
; RAX/RBX/RCX/RDX/RSI/RDI y flags volatiles. Tres intervalos de HPET.
clock_open:
    mov rbx, APIC
    mov rsi, HPET
    mov eax, [rbx+0x20]
    shr eax, 24
    cmp al, [bsp_id]
    jne .reject
    cmp dword [rbx+0x80], 0
    jne .reject
    mov ecx, 0x100
.scan:
    mov eax, [rbx+rcx]
    or eax, [rbx+rcx+0x100]
    jnz .reject
    add ecx, 16
    cmp ecx, 0x180
    jb .scan
    test dword [rbx+0x320], 0x10000
    jz .reject
    cmp dword [rsi+4], 10000000
    jne .reject
    mov eax, [rsi]
    cmp eax, [hpet_id]
    jne .reject
    and eax, 0x3f00
    cmp eax, 0x2200
    jne .reject
    test dword [rsi+0x10], 2
    jnz .reject
%ifdef INPUT_UNIFIED
    ; Mantener los registros de tiempo dentro de un desplazamiento de 8 bits.
    %define HBASE 0x100
    %define ABASE 0x370
    add rsi, HBASE
%else
    %define HBASE 0
    %define ABASE 0
%endif
    mov eax, [rsi+0x100-HBASE]
    or eax, [rsi+0x120-HBASE]
    test al, 4
    jnz .reject
    mov eax, [rsi+0x140-HBASE]
    and eax, 0x812c
    cmp eax, 0x8020
    jne .reject
    jmp .ready
.reject:
    jmp .fail
.ready:
    mov al, 0xff
    out 0xa1, al
    out 0x21, al
    mov dword [rbx+0xf0], 0x13f
%ifdef INPUT_UNIFIED
    add rbx, 0x370
%endif
    mov dword [rbx+0x350-ABASE], 0x700
    mov dword [rbx+0x3e0-ABASE], 3
    ; Prefijo MSI x86. El destino fisico proviene de MADT y del ID local.
    movzx eax, byte [bsp_id]
    shl eax, 12
    or eax, 0xfee00000
    shl rax, 32
    or al, 48
    mov [rsi+0x150-HBASE], rax
    mov dword [rsi+0x10-HBASE], 1
    xor edi, edi
.sample:
    ; El vencimiento local a 100 ms limita una muestra sin MSI.
    mov dword [rbx+0x320-ABASE], 49
    mov dword [rbx+0x380-ABASE], 6250000
    mov rax, [rsi+0xf0-HBASE]
    mov [last_tick], rax
    add rax, 2*QUANTUM
    mov [watch_due], rax
    mov [rsi+0x148-HBASE], rax
    mov dword [rsi+0x140-HBASE], 0x4004
    cmp [rsi+0xf0-HBASE], rax
    jae .fail
    sti
    hlt
sample_resume:
    cli
    mov eax, 6250000
    sub eax, [rbx+0x390-ABASE]
    jbe clock_open.fail
    mov dword [rbx+0x380-ABASE], 0
    mov rcx, [rsi+0xf0-HBASE]
    sub rcx, [last_tick]
    cmp rcx, 2*QUANTUM
    jb clock_open.fail
    cmp rcx, 8*QUANTUM
    ja clock_open.fail
    imul rax, QUANTUM
    xor edx, edx
    div rcx
    cmp eax, 300000
    jb clock_open.fail
    cmp eax, 500000
    ja clock_open.fail
    lea rdx, [samples]
    mov [rdx+rdi*4], eax
    inc edi
    cmp edi, 3
    jb clock_open.sample
    ; Mediana de las tres cuentas, quantum nominal 100 ms / 16.
    mov ecx, [samples]
    mov edx, [samples+4]
    cmp ecx, edx
    jbe .sorted
    xchg ecx, edx
.sorted:
    cmp eax, ecx
    cmovb eax, ecx
    cmp eax, edx
    cmova eax, edx
    mov [period], eax
    mov edx, 0x20031
    cmp byte [lost], 0
    je .arm
    or edx, 0x10000
.arm:
    mov [rbx+0x320-ABASE], edx
    mov [rbx+0x380-ABASE], eax
    cmp [rbx+0x380-ABASE], eax
    jne clock_open.fail
    mov byte [calibrating], 0
    mov rax, [rsi+0xf0-HBASE]
    mov [last_tick], rax
    add rax, 4*QUANTUM
    mov [watch_due], rax
    mov [rsi+0x148-HBASE], rax
    mov dword [rsi+0x140-HBASE], 0x4004
    cmp [rsi+0xf0-HBASE], rax
    jae clock_open.fail
    jmp domain_launch
clock_open.fail:
    ; Ninguna ruta a CPL3 tras rechazo. Enmascarar antes de parar.
    mov dword [abs APIC+0x320], 0x10031
    mov dword [abs APIC+0x380], 0
    mov al, 'C'
    out 0xe9, al
    jmp domain_stop
