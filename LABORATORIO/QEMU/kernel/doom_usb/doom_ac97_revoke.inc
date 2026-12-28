; Variante Q35: ninguna hoja se devuelve sin Completion Wait.
; R8=estado controlador. R9/R10 conservan el recibo DCH.
section .text
ac97_flush_pt:
    mov rdi, AC_PT
    xor eax, eax
    mov ecx, 512
    rep stosq
    movzx eax, byte [r8+0x15]
    shl eax, 9
    add eax, AC_OLD_ACK
    jmp wait_dma

; R14=base fisica; RDI=primer PTE; BDL y PCM de solo lectura.
ac97_fill_pt:
    lea rax, [r14+ac97_delta+1]
    bts rax, 61
    stosq
    lea rax, [r14+doom_data_delta+DOOM_AC97_PCM+1]
    bts rax, 61
    mov ecx, AC_DMA_PAGES
.fill:
    stosq
    add rax, PAGE
    loop .fill
    ret

ac97_publish_next:
    mov r14, cr3
    sub r14, 5*PAGE
    mov rdi, AC_PT+64*8
    call ac97_fill_pt
    mov rdi, AC_STATE
    mov eax, 0x41000
    jmp ac97_write_bdl

; BME xHCI ya apagado y su hoja retirada. No mover la cola hacia atras.
section .aux
ac97_usb_retire:
    mov rax, [_start+13*PAGE]
    mov rdi, AC_CMD
    lea rsi, [rdi+AC_NEW_ACK]
    add rdi, rax
    mov ecx, 4
    rep movsq
    add eax, 32
    mov [rdi-8], rax
    call wait_dma
    jmp domain_fault.retired
