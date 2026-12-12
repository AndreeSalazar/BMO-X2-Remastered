; BSP, IF=0. RBX=xAPIC. RAX/RCX/RDX/RSI/RDI volatiles, marco de 64 B.
; PM Timer Q35 a 3579545 Hz. Cada lectura usa los 24 bits bajos.
%define REFERENCE_COUNT 2097152
%define TARGET_PM 357956        ; Redondeo superior y un tick de fase.
arm_wait:
    mov dword [rbx+0x320], 0xe0
    jmp sleep_local
calibrate:
    mov eax, REFERENCE_COUNT
    mov dword [rbx+0x320], 0xe0
sleep_local:
    ; No dormir con cuenta cero. El vector 225 solo pertenece a la cancelacion.
    test eax, eax
    jz stop_local
    mov edi, eax
    mov dword [delivered], 0
    mov dword [attempts], 8
    mov dword [armed], 1
    call watch_arm
    mov edx, 0x608
    in eax, dx
    cmp dword [wakeups], 4
    jae .rearm
    mov [pm_start], eax
.rearm:
    mov [rbx+0x380], edi
    cmp [rbx+0x380], edi
    jne stop_local
    cmp byte [wait_state], WAIT_PENDING
    je run_blocked
idle_local:
    ; La sombra de STI cubre HLT. IST3 retorna exactamente a CLI.
    sti
    hlt
resumed:
    cli
    cmp dword [delivered], 1
    je .measure
    dec dword [attempts]
    jnz idle_local
    jmp stop_local
.measure:
    ; No reutilizar un vector aun pendiente. Un rescate durante una muestra
    ; solo autoriza repetirla una vez. El tiempo de HPET no entra en la mediana.
    test dword [rbx+0x270], 1
    jnz stop_local
    test dword [rbx+0x260], 0x10000
    jnz stop_local
    mov eax, [rescues]
    cmp eax, [retries]
    je .read
    mov edx, [wakeups]
    cmp edx, 4
    jae .read
    cmp edx, [last_retry]
    je stop_local
    mov [last_retry], edx
    inc dword [retries]
    dec dword [wakeups]
    mov eax, REFERENCE_COUNT
    jmp arm_wait
.read:
    mov edx, 0x608
    in eax, dx
    sub eax, [pm_start]
    and eax, 0xffffff
    cmp eax, 3580
    jb stop_local
    cmp eax, 1789772
    ja stop_local
    mov ecx, [wakeups]
    dec ecx
    cmp ecx, 7
    ja stop_local
    lea rsi, [samples]
    mov [rsi+rcx*4], eax
    cmp ecx, 3
    jae .finish
    cmp ecx, 2
    jb calibrate

    ; Mediana de tres intervalos. La cota anterior impide division
    ; por cero y asegura que el cociente cabe en 32 bits.
    mov edx, [rsi]
    mov ecx, [rsi+4]
    cmp edx, ecx
    jbe .sorted
    xchg edx, ecx
.sorted:
    cmp eax, ecx
    cmovb ecx, eax
    cmp ecx, edx
    cmovb ecx, edx
    mov rax, REFERENCE_COUNT*TARGET_PM-1
    xor edx, edx
    div rcx
    inc eax
    mov [period], eax
    ; Alarma corta que CPL3 debe retirar antes del vencimiento.
    mov dword [delivered], 0
    shr eax, 2
    mov dword [rbx+0x320], 0xe1
    mov [rbx+0x380], eax
    mov qword [timer_grant+8], 0x40501
    jmp return_clock
.finish:
    ; El coste de despertar sesga la calibracion. Nunca acreditar antes
    ; de 100 ms. Todos los rearmes conservan la epoca original.
    cmp eax, 447443
    ja stop_local
    cmp ecx, 3
    je .deadline
    cmp eax, [rsi+rcx*4-4]
    jbe stop_local
.deadline:
    cmp eax, TARGET_PM
    jae .credit
    cmp ecx, 7
    jae stop_local
    mov edi, TARGET_PM
    sub edi, eax
    ; Si ya hubo una correccion insuficiente, sumar un milisegundo
    ; nominal para no agotar el cupo por errores de redondeo o latencia.
    cmp ecx, 3
    je .scale
    add edi, 3580
.scale:
    mov eax, [period]
    imul rax, rdi
    add rax, TARGET_PM-1
    xor edx, edx
    mov ecx, TARGET_PM
    div rcx
    jmp arm_wait
.credit:
    cmp byte [wait_state], WAIT_IDLE
    jne stop_local
    mov byte [wait_state], WAIT_DONE
    inc qword [ticks]
    jmp stop_local

cancel_local:
    ; IF sigue a cero en CPL3. No conceder exito si ya vencio o hay IRQ pendiente.
    mov qword [timer_grant+8], 0
    mov dword [rbx+0x320], 0x100e1
    mov eax, [rbx+0x390]
    mov dword [rbx+0x380], 0
    test eax, eax
    jz stop_local
    test dword [rbx+0x270], 3
    jnz stop_local
    cmp dword [rbx+0x390], 0
    jne stop_local
    mov [cancel_left], eax
    mov qword [timer_grant+8], 0x10501
    jmp start_slices
return_clock:
    pop rdi
    pop rsi
    pop rbx
    xor eax, eax
    xor edx, edx
    jmp dispatch.return
