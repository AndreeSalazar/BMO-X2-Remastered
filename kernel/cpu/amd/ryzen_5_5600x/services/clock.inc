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
    mov eax, [rdi+4]
    mov [period_fs], eax
    sub eax, 1000000
    cmp eax, 99000000
    ja unexpected
    mov ecx, [rdi]
    shr ecx, 8
    ; El bit 13 indica contador de 64 bits.
    test cl, 32
    jz unexpected
    and ecx, 31
    inc ecx
    lea rsi, [rdi+0x100]
.compare:
    test byte [rsi], 4
    jnz unexpected
    add rsi, 32
    loop .compare
    cmp dword [rdi+16], 1
    ja unexpected
    je .running
    mov dword [rdi+16], 1
.running:
    mov rdx, [abs REF]
    mov ecx, 65536
.progress:
    cmp [abs REF], rdx
    ja .valid
    loop .progress
    jmp unexpected
.valid:
    mov byte [clock_ready], 1
.pulse:
    mov dword [r9+QUANTUM], 0x40000
    call sleep_once
    jmp task_start
