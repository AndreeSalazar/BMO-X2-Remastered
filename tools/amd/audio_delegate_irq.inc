; Banco Q35 AC97. PIC separado de la sonda normal; no instala en metal.
section .text.irq progbits alloc exec nowrite align=1
irq_setup:
    mov eax, CONFIG+0x3c
    call pci_read
    cmp ah, 1
    jne fail
    cmp al, 10
    je .line
    cmp al, 11
    jne fail
.line:
    mov [r14+36], al
    movzx ebx, al
    sub ebx, 8
    lea rdi, [test_idt]
    mov ecx, 0x30
    lea rax, [fail]
    mov dx, cs
.gates:
    call irq_gate
    add rdi, 16
    loop .gates
%ifdef ONE_SHOT
    lea rdi, [test_idt+0x28*16]
    lea rax, [irq_rtc]
    call irq_gate
%else
    lea rdi, [test_idt+0x20*16]
    lea rax, [irq_timer]
    call irq_gate
    lea rdi, [rdi+8*16]
%endif
    shl ebx, 4
    add rdi, rbx
    shr ebx, 4
    lea rax, [irq_sound]
    call irq_gate
    lea rax, [test_idt]
    mov [test_idtr+2], rax
    mov word [test_idtr], 0x30*16-1
    lidt [test_idtr]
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
    mov ecx, ebx
    mov ah, 1
    shl ah, cl
    mov dx, 0x4d1
    in al, dx
    or al, ah
    out dx, al
    mov al, ah
    not al
%ifdef ONE_SHOT
    and al, 0xfe ; IRQ8 y la linea AC97.
    out 0xa1, al
    mov al, 0xfb ; Solo cascada, PIT enmascarado.
    out 0x21, al
    jmp rtc_arm
%else
    out 0xa1, al
    mov al, 0xfa
    out 0x21, al
    ; PIT ~100 Hz. Es un limite de espera, no un testigo de audio.
    mov al, 0x34
    out 0x43, al
    mov ax, 11932
    out 0x40, al
    mov al, ah
    out 0x40, al
    ret
%endif

; Descriptor de interrupcion con CS de entrega. RAX/DX/RCX intactos.
irq_gate:
    mov [rdi], ax
    mov [rdi+2], dx
    mov word [rdi+4], 0x8e00
    mov r8, rax
    shr r8, 16
    mov [rdi+6], r8w
    shr r8, 16
    mov [rdi+8], r8d
    mov dword [rdi+12], 0
    ret

irq_wait:
.loop:
    sti
    hlt
.resume:
    cli
    cmp dword [r14+28], 0
    jne .device
%ifdef ONE_SHOT
    cmp dword [r14+32], 1
%else
    cmp dword [r14+32], 100
%endif
    jb .loop
    mov byte [r14+37], 2
    lea edx, [r13+0x16]
    in ax, dx
    ret
.device:
%ifdef ONE_SHOT
    call rtc_disable
%endif
    mov byte [r14+37], 1
    mov ax, [r14+38]
    ret

%ifndef ONE_SHOT
irq_timer:
    inc dword [r14+32]
    mov al, 0x20
    out 0x20, al
    iretq
%endif

irq_sound:
    lea edx, [r13+0x16]
    in ax, dx
    test ax, FIFOE
    jnz fail
    mov cx, ax
    and ax, (LVBCI|DCH)
    cmp ax, LVBCI|DCH
    jne fail
    mov [r14+38], cx
    inc dword [r14+28]
    mov ax, LVBCI
    out dx, ax
    mov al, 0xff
    out 0xa1, al
    mov al, 0x20
    out 0xa0, al
    out 0x20, al
    iretq

section .bss nobits alloc noexec write align=16
alignb 16
test_idt: resb 0x30*16
test_idtr: resb 10

%ifdef ONE_SHOT
%include "audio_delegate_rtc.inc"
%endif
