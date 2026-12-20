; Banco de traduccion DMA Q35. Solo el RID del AC97, hojas de lectura.
section .text.iommu_setup progbits alloc exec nowrite align=1
%macro pa 2
    lea %1, [%2]
    sub %1, AUDIO_HI
    add %1, r15
%endmacro

iommu_start:
    mov eax, 0x80001000
    call pci_read
    cmp eax, 0x14191022
    jne fail
    lea r11, [abs IOMMU_MMIO]
    cmp qword [r11+0x18], 0
    jne fail
    pa rax, audio_dma_pt
    or eax, 0x203
    bts rax, 61
    mov [audio_dma_dte+AUDIO_RID*32], rax
    mov qword [audio_dma_dte+AUDIO_RID*32+8], 1
    pa rax, audio_dma_dte
    or eax, 1
    mov [r11], rax
    cmp [r11], rax
    jne fail
    pa rax, audio_dma_cmd
    bts rax, 59
    mov [r11+8], rax
    cmp [r11+8], rax
    jne fail
    mov edi, 1
    call iommu_publish
    mov qword [r11+0x18], 0x1001
    cmp qword [r11+0x18], 0x1001
    jne fail
    mov rax, 0x2000000000000000 | AUDIO_RID
    mov [audio_dma_cmd], rax
    mov eax, 16
    jmp iommu_acknowledge

; EDI: pagina IOVA de la lista; el PCM empieza en la hoja siguiente.
iommu_publish:
    lea r8, [audio_dma_pt]
    lea rdi, [r8+rdi*8]
    pa rax, bdl
    or eax, 1
    bts rax, 61
    stosq
    pa rax, pcm
    or eax, 1
    bts rax, 61
    mov ecx, AUDIO_DMA_PAGES
.put:
    stosq
    add rax, 4096
    loop .put
    ret

section .text.iommu_retire progbits alloc exec nowrite align=1
; EDI: pagina IOVA de la lista, ECX y RAX volatiles.
iommu_remove:
    mov esi, edi
    lea r8, [audio_dma_pt]
    lea rdi, [r8+rdi*8]
    xor eax, eax
    mov ecx, AUDIO_DMA_PAGES+1
    rep stosq
    shl esi, 12
    mov eax, [audio_dma_tail]
    lea rdi, [audio_dma_cmd]
    add rdi, rax
    mov ecx, AUDIO_DMA_PAGES+1
    mov rdx, 0x3000000100000000
.next:
    mov [rdi], rdx
    mov [rdi+8], rsi
    add rdi, 16
    add esi, 4096
    loop .next
    add eax, 16*(AUDIO_DMA_PAGES+1)
    jmp iommu_acknowledge

; EAX = offset donde se escribe Completion Wait. La cola nunca da vuelta.
iommu_acknowledge:
    cmp eax, 4096-16
    ja fail
    lea rdi, [audio_dma_cmd]
    add rdi, rax
    add eax, 16
    mov ecx, eax
    pa rax, audio_dma_ack
    or rax, 1
%ifdef HANDOFF_HOLD
    cmp ecx, 0x400
    jne .store
    and al, 0xfe
.store:
%endif
    bts rax, 60
    mov [rdi], rax
    mov [rdi+8], rcx
    lea r11, [abs IOMMU_MMIO]
    lea rdx, [abs IOMMU_RING]
    mov [rdx+8], rcx
    mov eax, 0x10000
.wait:
    cmp [audio_dma_ack], rcx
    je .done
    pause
    dec eax
    jnz .wait
    jmp fail
.done:
    cmp [rdx], rcx
    jne fail
    mov [audio_dma_tail], ecx
    ret

; Control defensivo: pedir a la misma funcion la lista que acaba de
; perder, sin mapear la nueva. RUN se retira en seguida; no se deja
; consumir una segunda entrada ni se le concede otro rango.
iommu_revoke_first:
    mov edi, 1
    call iommu_remove
    mov eax, [audio_dma_tail]
    mov [r14+104], eax
%ifndef AUDIO_HANDOFF
    lea edx, [r13+0x1b]
    mov al, 2
    out dx, al
    lea edx, [r13+0x10]
    mov eax, IOVA_FIRST
    out dx, eax
    lea edx, [r13+0x15]
    xor eax, eax
    out dx, al
    call reopen_master_on
    lea edx, [r13+0x1b]
    mov al, 1
    out dx, al
    xor eax, eax
    out dx, al
    in al, dx
    test al, 1
    jnz fail
    call iommu_bus_off
%endif
    mov edi, IOVA_SECOND/4096
    jmp iommu_publish

iommu_end:
    call iommu_bus_off
    mov edi, IOVA_SECOND/4096
    call iommu_remove
    mov eax, [audio_dma_tail]
    mov [r14+108], eax
    ret

iommu_bus_off:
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
    ret

section .audio_iommu_state nobits alloc noexec write align=4096
audio_dma_dte: resb 8192
audio_dma_pt: resb 4096
audio_dma_cmd: resb 4096
bdl: resb 4096
audio_dma_ack: resq 1
audio_dma_tail: resd 1
