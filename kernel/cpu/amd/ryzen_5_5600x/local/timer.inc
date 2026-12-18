; Solo Q35 TCG. Referencia de 100 MHz y MSI de difusion cada 5 ms.
; BSP programa HPET2 una vez. IF=0 salvo en HLT y tareas de control.
timer_open:
    mov eax, [r10+0x20]
    shr eax, 24
    cmp eax, r8d
    jne unexpected
    cmp dword [r10+0x80], 0
    jne unexpected
%ifdef AMD_BOARD
%include "cpu/amd/ryzen_5_5600x/services/clock.inc"
%else
    mov ecx, 0x100
.scan:
    mov eax, [r10+rcx]
    test eax, eax
    jnz unexpected
    mov eax, [r10+rcx+0x100]
    cmp ecx, 0x110
    jne .test
    and eax, ~(1<<17)
.test:
    test eax, eax
    jnz unexpected
    add ecx, 16
    cmp ecx, 0x180
    jb .scan
    test dword [r10+0x320], 0x10000
    jz unexpected
    mov dword [r10+0x350], 0x10000
    mov dword [r10+0x360], 0x10000
    mov dword [r10+0xf0], 0x13f
    mov dword [r10+0x3e0], 3
    test r8d, r8d
    jnz calibrate
    mov rdi, HPET
    cmp dword [rdi+4], 10000000
    jne unexpected
    test byte [rdi+16], 2
    jnz unexpected
    mov eax, [rdi+0x140]
    and eax, 0x8014
    cmp eax, 0x8010
    jne unexpected
    test dword [rdi+0x100], 4
    jnz unexpected
    test dword [rdi+0x120], 4
    jnz unexpected
    mov dword [rdi+16], 0
    add rdi, 0x100
    mov dword [rdi+0x54], 0xfeeff000
    mov dword [rdi+0x50], 49
.enable:
    mov dword [rdi+0x40], 0x414c
    mov eax, [rdi-16]
    add eax, 500000
    mov [rdi+0x48], eax
    mov dword [rdi+0x48], 500000
    mov dword [abs HPET+16], 1

; El LAPIC limita la calibracion a 100 ms incluso sin MSI.
; La cuenta transcurrida y el intervalo real producen un turno de 1.25 ms.
calibrate:
    mov dword [r9+QUANTUM], BACKUP
.sample:
    mov byte [r9+SAMPLED], 0
    call sleep_once
    mov eax, BACKUP
    sub eax, [r10+0x390]
    mov rcx, [abs REF]
    sub rcx, [r9+START]
    mov dword [r10+0x380], 0
    cmp byte [r9+SAMPLED], 1
    jne .bad
    cmp rcx, 10000000
    jae .bad
    cmp ecx, 1000000
    jb .bad
    mov [r9+ELAPSED], ecx
    mov [r9+COUNTS], eax
    imul rax, 125000
    xor edx, edx
    div rcx
    cmp rax, 65000
    jb .bad
    cmp eax, 100000
    ja .bad
    mov [r9+QUANTUM], eax
    jmp task_start
.bad:
    inc dword [r9+RETRIES]
    cmp dword [r9+RETRIES], 1
    je .sample
    jmp unexpected

; IF=0. Solo RAX volatil. En calibracion el contador sigue hasta la lectura.
%endif
sleep_once:
%ifdef AMD_PAIR
    push rax
    call arm_timer
    pop rax
%else
    call arm_timer
%endif
.idle:
    sti
    hlt
.woke:
    cli
    cmp byte [r9+ARMED], 0
    jne .idle
    ret
arm_timer:
    mov byte [r9+ARMED], 1
.source:
    mov dword [r10+0x320], 48
%ifdef AMD_BOARD
    mov eax, [abs REF]
%else
    mov rax, [abs REF]
%endif
    mov [r9+START], rax
.count:
    mov eax, [r9+QUANTUM]
    test eax, eax
    jz unexpected
.arm:
    mov [r10+0x380], eax
    cmp [r10+0x380], eax
    jne unexpected
    ret

; Guardar 15 GPR mas marco IST3 de 40 B. R8..R10 fijos del ensayo.
local_irq:
%assign n 15
%rep 8
    push r%+n
%assign n n-1
%endrep
    push rdi
    push rsi
    push rbp
    push rbx
    push rdx
    push rcx
    push rax
%ifdef AMD_PAIR
    cld
    ; Los GPR de usuario no identifican al dueno. IST3 determina la pagina.
    mov r9, rsp
    and r9, -PAGE
    add r9, SLOT_BASE
    mov r8d, [r9+TAG]
    mov r10, APIC
%endif
    lea rbp, [rsp+120]
    lea rax, [r9+IRQ_TOP-40]
    cmp rbp, rax
    jne .bad
%ifdef AMD_PAIR
    cmp qword [rbp+8], 0x33
    je user_frame
%endif
    cmp qword [rbp+8], 8
    jne .bad
    cmp qword [rbp+32], 16
    jne .bad
    mov eax, [rbp+16]
    and eax, 0x600
    cmp eax, 0x200
    jne .bad
    cmp byte [r9+ARMED], 1
    jne .bad
    mov rax, [r9+STACK_PTR]
    mov rdx, [rbp]
%ifndef AMD_PAIR
    cmp byte [r9+TURN], 1
    je .first
    cmp byte [r9+TURN], 2
    je .second
    %endif
    sub rax, 8
%ifdef AMD_PAIR
    cmp rdx, H+(wait_woke-_start)
    jne .pulse
    test byte [r9+EVENT], 4
    jz .bad
    jmp .resume
.pulse:
%endif
    cmp rdx, H+(sleep_once.woke-_start)
    jne .bad
.resume:
    ; Al volver de HLT no admitir una segunda IRQ antes del CLI.
    and byte [rbp+17], 0xfd
    jmp .stack
.bad:
    jmp unexpected
%ifndef AMD_PAIR
.second:
    sub rax, B_GAP
    cmp rdx, H+(task_b-_start)
    jb .bad
    cmp rdx, H+(task_b_end-_start)
    jb .stack
    jmp .bad
.first:
    cmp rdx, H+(task_a-_start)
    jb .bad
    cmp rdx, H+(task_a_end-_start)
    jae .bad
%endif
.stack:
    cmp [rbp+24], rax
    jne .bad
    mov eax, [r10+0x110]
%ifdef AMD_BOARD
    mov ecx, [abs REF]
    sub ecx, [r9+START]
    jz .bad
    js .bad
    cmp eax, 1<<18
    je .timed
    cmp eax, 1<<16
    jne .bad
    cmp dword [r10+0x390], 0
    jne .early
    inc dword [r9+TICKS]
    jmp .stop
.timed:
    cmp byte [r9+ACTIVE], 1
    je .count_ipi
    cmp byte [r9+RELOADED], 1
    jne .bad
    jmp .early
.count_ipi:
    inc dword [r9+IPIS]
    cmp qword [rbp], H+(wait_woke-_start)
    jne .early
    ; RETRIES libre en 04. Contar solo una IPI en el HLT de WAIT.
    inc dword [r9+RETRIES]
    jmp .early
%else
    mov rcx, [abs REF]
    sub rcx, [r9+START]
    cmp dword [r9+QUANTUM], BACKUP
    jne .timed
    bt eax, 16
    jc .stop
    bt eax, 17
    jnc .bad
    cmp rcx, 1000000
    jb .early
    mov byte [r9+SAMPLED], 1
    jmp .done
.timed:
%ifdef AMD_PAIR
    bt eax, 18
    jnc .clock
    cmp byte [r9+ACTIVE], 1
    je .count_ipi
    ; IPI ya en vuelo al retirar la primera pareja. EOI sin entrega.
    cmp byte [r9+RELOADED], 1
    jne .bad
    jmp .early
.count_ipi:
    inc dword [r9+IPIS]
    jmp .early
.clock:
%endif
    bt eax, 16
    jc .local
    bt eax, 17
    jnc .bad
    inc dword [r9+WATCH]
    cmp rcx, 2000000
    jb .early
    bt dword [r10+0x210], 16
    jc .early
    inc dword [r9+RESCUE]
    jmp .stop
.local:
    cmp rcx, 100000
%ifdef AMD_PAIR
    jb .late
%else
    jb .bad
%endif
    inc dword [r9+TICKS]
%endif
.stop:
    mov dword [r10+0x380], 0
.done:
    mov dword [r10+0x320], 0x10030
    bt dword [r10+0x210], 16
    jc .bad
    mov byte [r9+ARMED], 0
.early:
    mov dword [r10+0xb0], 0
    cmp byte [r9+ARMED], 0
    jne restore_gpr
%ifdef AMD_PAIR
    cmp qword [rbp+8], 0x33
    jne restore_gpr
%else
    cmp byte [r9+TURN], 1
    jb restore_gpr
    cmp byte [r9+TURN], 2
    ja restore_gpr
%endif
    jmp switch_out
%ifndef AMD_BOARD
%ifdef AMD_PAIR
.late:
    ; Un vector 48 pendiente al retirar la primera pareja puede llegar
    ; en el HLT de la barrera. Solo EOI si el nuevo contador sigue vivo.
    cmp byte [r9+RELOADED], 1
    jne .reject
    cmp byte [r9+ACTIVE], 0
    jne .reject
    cmp dword [r10+0x390], 0
    jne .early
.reject:
    jmp .bad
%endif
%endif
