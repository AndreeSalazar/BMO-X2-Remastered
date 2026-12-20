; Banco AC97 exclusivo de Q35. No es un controlador para metal.
bits 64
default rel
global _start, witness
%include "entry/limine.inc"

%define CONFIG 0x8000d800
%define IO_CFG 0xcf8
%define WORK 32000000
%define PERIOD_BYTES 3840
%define NUM_PERIODS 30
%define PERIOD_WORDS (PERIOD_BYTES/2)
%define DCH 1
%define LVBCI 4
%define FIFOE 16
%ifdef AUDIO_IOMMU
    %define AUDIO_HI 0xffffffff80000000
    %define AUDIO_RID 0xd8
    %define IOMMU_MMIO (AUDIO_HI+0x100000)
    %define IOMMU_RING (AUDIO_HI+0x102000)
    %define IOVA_FIRST 0x1000
    %define IOVA_SECOND 0x40000
    %define AUDIO_DMA_PAGES ((PERIOD_BYTES*NUM_PERIODS+4095)/4096)
%endif

section .text progbits alloc exec nowrite align=16
_start:
    cli
    cld
    lea rsp, [stack_top]
    call vm_guard
    cmp qword [base_revision + LIMINE_REV_ACK], 0
    jne fail
    mov rsi, [executable_address_response]
    test rsi, rsi
    jz fail
    lea rax, [_start]
    cmp [rsi+16], rax
    jne fail
    mov r15, [rsi+8]
    test r15d, 4095
    jnz fail
    cmp r15, 0x100000
    jb fail
%ifdef RING3_WAIT
    extern __audio_image_end,__audio_control,__audio_bank,__audio_state
    lea rax, [__audio_image_end]
%else
    lea rax, [image_end]
%endif
    sub rax, [rsi+16]
    add rax, r15
    cmp rax, 128*1024*1024
    ja fail

    mov eax, CONFIG
    call pci_read
    cmp eax, 0x24158086
    jne fail
    mov eax, CONFIG+0x10
    call pci_read
    test al, 1
    jz fail
    and eax, 0xffffff00
    cmp eax, 0x1000
    jb fail
    cmp eax, 0xff00
    ja fail
    mov r12d, eax
    mov eax, CONFIG+0x14
    call pci_read
    test al, 1
    jz fail
    and eax, 0xffffffc0
    cmp eax, 0x1000
    jb fail
    cmp eax, 0xffc0
    ja fail
    mov r13d, eax
    mov eax, CONFIG+4
    mov dx, IO_CFG
    out dx, eax
    mov dx, 0xcfc
    in ax, dx
%ifdef AUDIO_IOMMU
    and ax, ~4
    or ax, 1
%else
    or ax, 5
%endif
    out dx, ax

    lea edx, [r13+0x2c]
    mov eax, 2
    out dx, eax
    mov edx, r12d
    xor eax, eax
    out dx, ax
    lea edx, [r12+2]
%ifdef WAIT_CANCEL
    mov ax, 0x8000
%endif
    out dx, ax
    lea edx, [r12+0x18]
    xor eax, eax
    out dx, ax
    lea edx, [r13+0x1b]
    mov al, 2
    out dx, al
%ifdef REOPEN
%ifdef RING3_WAIT
    lea r14, [witness]
    call ring3_stage
%endif
%ifdef AUDIO_IOMMU
    call iommu_start
%endif
    call reopen_probe
%endif
    lea rdi, [bdl]
%ifdef AUDIO_IOMMU
    mov eax, IOVA_SECOND+4096
%else
    lea rax, [pcm]
    lea r8, [_start]
    sub rax, r8
    add rax, r15
%endif
    mov ecx, NUM_PERIODS
.descriptor:
    mov [rdi], eax
    mov dword [rdi+4], PERIOD_WORDS
    add eax, PERIOD_BYTES
    add rdi, 8
    loop .descriptor

    lea r14, [witness]
%ifdef RING3_WAIT
%ifndef REOPEN
    call ring3_stage
%endif
%endif
    lea edx, [r13+0x10]
%ifdef AUDIO_IOMMU
    mov eax, IOVA_SECOND
%else
    lea rax, [bdl]
    lea r8, [_start]
    sub rax, r8
    add rax, r15
%endif
    out dx, eax
    lea edx, [r13+0x15]
    mov al, NUM_PERIODS-1
    out dx, al
%ifdef REOPEN
    call reopen_master_on
%endif
    lea edx, [r13+0x1b]
%ifdef DELEGATE_IRQ
    call irq_setup
    lea edx, [r13+0x1b]
%endif
%ifdef SEND
    mov al, 1
%ifdef DELEGATE_IRQ
%ifndef SUPPRESS_IRQ
    mov al, 5 ; RUN + LVBIE, solo avisa al terminar el lote.
%endif
%endif
%else
    xor eax, eax
%endif
    out dx, al
%ifdef REOPEN
    lea edx, [r13+0x10]
    in eax, dx
    mov [r14+68], eax
%endif
    call position
    mov [r14], eax
    ; En todo este lote el CPU no toca el dispositivo ni su bufer.
    mov ecx, WORK
    xor eax, eax
.work:
    add rax, rcx
    dec ecx
    jnz .work
.work_end:
    mov [r14+8], rax
    call position
    mov [r14+4], eax
%ifdef RING3_WAIT
    call ring3_enter
%elifdef DELEGATE_IRQ
    call irq_wait
%elifdef SEND
    mov ecx, 0x1000000
.wait:
    lea edx, [r13+0x16]
    in ax, dx
    test ax, FIFOE
    jnz fail
    test ax, DCH
    jnz .done
    pause
    loop .wait
    jmp fail
.done:
    test ax, LVBCI
    jz fail
%else
    lea edx, [r13+0x16]
    in ax, dx
%endif
    mov [r14+16], ax
    call position
    mov [r14+20], eax
    lea edx, [r13+0x1b]
    xor eax, eax
    out dx, al
%ifdef AUDIO_IOMMU
    call iommu_end
%endif
%ifdef AUDIO_HANDOFF
    jmp handoff_enter
%endif
    mov byte [r14+24], 1
    mov al, 'A'
    jmp stop

section .text.device progbits alloc exec nowrite align=1
vm_guard:
    mov eax, 1
    cpuid
    bt ecx, 31
    jnc fail
    mov eax, 0x40000000
    cpuid
    cmp ebx, 0x54474354
    jne fail
    cmp ecx, 0x43544743
    jne fail
    cmp edx, 0x47435447
    jne fail
    ret

pci_read:
    mov dx, IO_CFG
    out dx, eax
    mov dx, 0xcfc
    in eax, dx
    ret

; CIV/PICB/CIV: no componer una muestra de dos periodos distintos.
position:
    mov ecx, 256
.again:
    lea edx, [r13+0x14]
    in al, dx
    movzx r8d, al
    lea edx, [r13+0x18]
    in ax, dx
    movzx r9d, ax
    lea edx, [r13+0x14]
    in al, dx
    cmp r8b, al
    je .stable
    loop .again
    jmp fail
.stable:
    cmp r8d, NUM_PERIODS
    jae fail
    cmp r9d, PERIOD_WORDS
    ja fail
    lea eax, [r8+1]
    imul eax, PERIOD_WORDS
    sub eax, r9d
    ret

fail:
    mov al, 'X'
stop:
    out 0xe9, al
.park:
    hlt
    jmp .park

limine_requests

section .pcm progbits alloc noexec nowrite align=4096
pcm:
incbin "pcm.bin"
times NUM_PERIODS*PERIOD_BYTES-($-pcm) db 0

section .bss nobits alloc noexec write align=4096
%ifndef AUDIO_IOMMU
bdl: resb 32*8
%endif
alignb 16
witness: resb 32
%ifdef DELEGATE_IRQ
    resb 8
%endif
%ifdef ONE_SHOT
    resb 8
%endif
%ifdef REOPEN
    resb 24
%endif
%ifdef RING3_WAIT
    resb 40
%ifdef REOPEN
    resb 16
%endif
%endif
alignb 16
stack: resb 2048
stack_top:
image_end:

%ifdef DELEGATE_IRQ
%include "audio_delegate_irq.inc"
%endif

%ifdef REOPEN
%include "audio_delegate_reopen.inc"
%endif

%ifdef RING3_WAIT
%include "audio_delegate_wait_map.inc"
%include "audio_delegate_wait_gate.inc"
%ifdef AUDIO_HANDOFF
%include "audio_delegate_handoff.inc"
%endif
%endif

%ifdef AUDIO_IOMMU
%include "audio_delegate_iommu.inc"
%endif
