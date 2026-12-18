; Sonda 04. R9 puesto y R10 LAPIC. IF=0. Sin MSI ni rutas de dispositivo.
; La cuenta local solo marca turnos. HPET da unidades crudas a WAIT.
    mov eax, [r10+0x30]
    shr eax, 16
    cmp al, 5
    jb unexpected
    mov ecx, 0x100
.scan:
    mov eax, [r10+rcx]
    or eax, [r10+rcx+0x100]
    jnz unexpected
    add ecx, 16
    cmp ecx, 0x180
    jb .scan
    mov eax, 0x10000
    mov [r10+0x320], eax
    mov [r10+0x330], eax
    mov [r10+0x340], eax
    mov [r10+0x350], eax
    mov [r10+0x360], eax
    mov [r10+0x370], eax
    mov dword [r10+0xf0], 0x13f
    mov dword [r10+0x3e0], 3
    test r8d, r8d
    jz .reference
    mov ecx, 0x4000000
.wait:
    cmp byte [clock_ready], 1
    je .pulse
    cmp byte [status], 0
    jne park
    pause
    loop .wait
    jmp unexpected
.reference:
    mov byte [stage], 6
    mov rdi, HPET
    ; Un unico escritor (BSP). PASO y DATO conservan la ultima prueba.
    mov byte [clock_step], 1
    mov eax, [rdi+4]
    mov [period_fs], eax
    mov [clock_value], eax
    sub eax, 1000000
    cmp eax, 99000000
    ja unexpected
    mov byte [clock_step], 2
.capabilities:
    mov ecx, [rdi]
    mov [mmio_id], ecx
    mov [clock_value], ecx
    test cl, cl
    jz unexpected
    ; COUNT_SIZE_CAP puede ser 0 o 1. Leer siempre la mitad baja.
    shr ecx, 8
    and ecx, 31
    inc ecx
    lea rsi, [rdi+0x100]
    mov byte [clock_step], 3
.compare:
    mov eax, [rsi]
    mov [clock_value], eax
    test al, 4
    jnz unexpected
    add rsi, 32
    loop .compare
    mov byte [clock_step], 4
.config:
    mov eax, [rdi+16]
    mov [clock_value], eax
    cmp eax, 1
    ja unexpected
    je .running
    mov dword [rdi+16], 1
.running:
    mov byte [clock_step], 5
    mov edx, [abs REF]
    mov [clock_value], edx
    mov ecx, 65536
.progress:
    mov eax, [abs REF]
    sub eax, edx
    jz .retry
    js unexpected
    jmp .valid
.retry:
    loop .progress
    jmp unexpected
.valid:
    mov [clock_value], eax
    mov byte [clock_step], 6
    mov byte [clock_ready], 1
.pulse:
    mov dword [r9+QUANTUM], 0x40000
    call sleep_once
    jmp task_start
