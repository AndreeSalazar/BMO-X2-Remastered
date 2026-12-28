; Solo sonda Q35. RX usuario y pila privada, DMA queda en el supervisor.
%define BASE_HI 0xffffffff80000000
%define USER_CODE 0x400000
%define USER_STACK 0x402000
%define AUDIO_TOKEN 0x10002

section .text.wait_setup progbits alloc exec nowrite align=1
ring3_stage:
    ; Tablas dedicadas: reusar la misma ventana virtual del ELF, sin U/S.
%macro connect 4
    lea rax, [%3]
    sub rax, BASE_HI
    add rax, r15
    or eax, %4
    mov [%1+8*%2], rax
%endmacro
    connect wait_root,511,wait_h_pdpt,3
    connect wait_h_pdpt,510,wait_h_pd,3
    connect wait_h_pd,0,wait_h_pt,3
    connect wait_root,0,wait_u_pdpt,7
    connect wait_u_pdpt,0,wait_u_pd,7
    connect wait_u_pd,2,wait_u_pt,7
    connect wait_u_pt,0,audio_user_image,5
    lea rax, [audio_user_stack]
    sub rax, BASE_HI
    add rax, r15
    or eax, 7
    bts rax, 63
    mov [wait_u_pt+16], rax
%ifdef AUDIO_HANDOFF
    connect wait_u_pt,4,pcm,5
    bts qword [wait_u_pt+32], 63
%endif
    lea rdi, [wait_h_pt]
    lea rsi, [_start]
    lea r8, [__audio_control]
    lea r9, [__audio_bank]
    lea r10, [__audio_state]
    lea r11, [__audio_image_end]
    mov rbx, r15
.map:
    lea rax, [rbx+1]
    cmp rsi, r8
    jb .put
    bts rax, 63
    cmp rsi, r9
    jb .write
    cmp rsi, r10
    jb .put
.write:
    or rax, 2
.put:
    stosq
    add rbx, 4096
    add rsi, 4096
    cmp rsi, r11
    jb .map
%ifdef AUDIO_IOMMU
    mov rax, 0x80000000fed8001b
    mov [wait_h_pt+256*8], rax
    add rax, 0x2000
    mov [wait_h_pt+258*8], rax
%endif
    mov ecx, 0xc0000080
    rdmsr
    or eax, 0x801 ; EFER.NXE y SCE.
    wrmsr
    mov rax, cr0
    bts rax, 16
    mov cr0, rax
    lea rax, [wait_root]
    sub rax, BASE_HI
    add rax, r15
    mov cr3, rax
    jmp ring3_descriptors

section .text.wait_tables progbits alloc exec nowrite align=1
ring3_descriptors:
    ; Descriptor TSS: pila confiable para fallos CPL3, IOPB fuera del TSS.
    lea rax, [wait_tss]
    mov [wait_gdt+42], ax
    shr rax, 16
    mov [wait_gdt+44], al
    mov [wait_gdt+47], ah
    shr rax, 16
    mov [wait_gdt+48], eax
    lea rax, [stack_top]
    mov [wait_tss+4], rax
    mov word [wait_tss+102], 104
    lea rax, [wait_gdt]
    mov [wait_gdtr+2], rax
    mov word [wait_gdtr], 55
    lgdt [wait_gdtr]
    push 8
    lea rax, [.cs]
    push rax
    retfq
.cs:
    mov ax, 0x10
    mov ss, ax
    mov ax, 0x28
    ltr ax
    mov ecx, 0xc0000081
    xor eax, eax
    mov edx, 8
    wrmsr
    mov ecx, 0xc0000082
    lea rax, [ring3_gate]
    mov rdx, rax
    shr rdx, 32
    wrmsr
    mov ecx, 0xc0000084
    mov eax, 0x44700
    xor edx, edx
    wrmsr
    ret

section .wait_meta progbits alloc noexec write align=8
wait_gdt:
    dq 0,0x00af9b000000ffff,0x00cf93000000ffff
    dq 0x00cff3000000ffff,0x00affb000000ffff
    dq 0x0000890000000067,0

section .wait_state nobits alloc noexec write align=4096
wait_root: resb 4096
wait_h_pdpt: resb 4096
wait_h_pd: resb 4096
wait_h_pt: resb 4096
wait_u_pdpt: resb 4096
wait_u_pd: resb 4096
wait_u_pt: resb 4096
audio_user_stack: resb 4096
wait_tss: resb 104
wait_gdtr: resb 10
alignb 8
wait_ksp: resq 1
wait_usp: resq 1
wait_rip: resq 1
wait_result: resq 1
wait_r12: resq 1
wait_r13: resq 1
wait_r14: resq 1
wait_r15: resq 1

section .user_audio progbits alloc noexec nowrite align=4096
audio_user_image:
incbin "audio-user.bin"
audio_user_end:
%ifdef AUDIO_HANDOFF
align 4096, db 0
handoff_peer_code:
incbin "audio-peer.bin"
%endif
