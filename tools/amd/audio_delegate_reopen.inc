; Prueba privilegiada Q35. Retirar el primer lote antes de reaprovechar
; la lista fisica de descriptores que compartiran las dos generaciones.
section .text.reopen progbits alloc exec nowrite align=1
reopen_probe:
    lea r14, [witness]
    mov byte [r14+60], 1
    ; Silenciar solo la primera salida virtual. El motor si consume DMA.
    lea edx, [r12+2]
    mov ax, 0x8000
    out dx, ax
    lea rdi, [bdl]
%ifdef AUDIO_IOMMU
    mov eax, IOVA_FIRST+4096
%else
    lea r8, [_start]
    lea rax, [pcm]
    sub rax, r8
    add rax, r15
%endif
    mov ecx, NUM_PERIODS
.descriptors:
    mov [rdi], eax
    ; Cada entrada repite el banco PCM de 600 ms, sin salir de el.
    mov dword [rdi+4], NUM_PERIODS*PERIOD_WORDS
    add rdi, 8
    loop .descriptors
%ifdef AUDIO_IOMMU
    mov eax, IOVA_FIRST
%else
    lea rax, [bdl]
    sub rax, r8
    add rax, r15
%endif
    lea edx, [r13+0x10]
    out dx, eax
    lea edx, [r13+0x15]
    mov al, NUM_PERIODS-1
    out dx, al
    call irq_setup
%ifdef AUDIO_IOMMU
    call reopen_master_on
%endif
    lea edx, [r13+0x1b]
    mov al, 1 ; Sin permiso de avisar: el respaldo debe vencer.
    out dx, al
%ifdef RING3_WAIT
    call ring3_enter
    push rax
    mov r8, 0x0000000201010001
    cmp [r14+72], r8
    jne fail
    cmp qword [r14+80], -4
    jne fail
    mov [r14+88], r8
    mov qword [r14+96], -4
%else
    call irq_wait
    push rax
%endif
    lea edx, [r13+0x10]
    in eax, dx
    mov [r14+64], eax
    pop rax
    cmp dword [r14+32], 1
    jne fail
    cmp byte [r14+37], 2
    jne fail
    test ax, DCH
    jnz fail
    mov [r14+48], ax
    lea edx, [r13+0x14]
    in al, dx
    cmp al, 1
    jb fail
    cmp al, NUM_PERIODS-1
    jae fail
    mov [r14+50], al
    mov al, 1
    call lease_can_reuse
    test al, al
    jnz fail
    mov byte [r14+51], 1

    ; El plazo no devuelve el prestamo. Detener el motor y confirmar
    ; DCH antes de cortar Bus Master Enable.
    lea edx, [r13+0x1b]
    xor eax, eax
    out dx, al
    in al, dx
    test al, 1
    jnz fail
    lea edx, [r13+0x16]
    in ax, dx
    test ax, DCH
    jz fail
    mov [r14+52], ax
    mov eax, CONFIG+4
    mov dx, IO_CFG
    out dx, eax
    mov dx, 0xcfc
    in ax, dx
    and ax, ~4
    out dx, ax
    in ax, dx
    test ax, 4
    jnz fail
    mov [r14+54], ax
%ifdef AUDIO_IOMMU
    call iommu_revoke_first
%endif
    mov byte [r14+61], 1
    mov byte [r14+60], 2
    mov al, 1
    call lease_can_reuse
    test al, al
    jnz fail
    mov byte [r14+56], 1
    mov al, 2
    call lease_can_reuse
    cmp al, 1
    jne fail
    mov byte [r14+57], 1

    ; Reset de canal con DMA deshabilitada. Solo entonces el lote
    ; siguiente podra volver a instalar descriptores y habilitarla.
    lea edx, [r13+0x1b]
    mov al, 2
    out dx, al
    lea edx, [r13+0x14]
    in al, dx
    test al, al
    jnz fail
    lea edx, [r12+2]
    xor eax, eax
    out dx, ax
    xor eax, eax
    mov dword [r14+28], eax
    mov qword [r14+32], rax
    mov qword [r14+40], rax
%ifdef RING3_WAIT
    mov qword [r14+72], rax
    mov qword [r14+80], rax
%endif
    ret

reopen_master_on:
    mov eax, CONFIG+4
    mov dx, IO_CFG
    out dx, eax
    mov dx, 0xcfc
    in ax, dx
    or ax, 4
    out dx, ax
    in ax, dx
    test ax, 4
    jz fail
    ret

; Compuerta de prueba, no es un token de produccion. AL = generacion.
lease_can_reuse:
    cmp al, [r14+60]
    jne .denied
    mov al, [r14+61]
    ret
.denied:
    xor eax, eax
    ret
