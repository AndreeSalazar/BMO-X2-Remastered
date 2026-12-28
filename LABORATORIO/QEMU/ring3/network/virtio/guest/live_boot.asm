; Banco exclusivo Q35 VirtIO. No instalar en metal.
bits 64
default rel
%define H 0xffffffff80000000
%include "entry/limine.inc"
global guest_idt, guest_pts
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [base_revision+16], 0
    jne domain_stop
    call virtual_only
    mov eax, 1
    cpuid
    not edx
    test edx, (1<<0)|(1<<24)|(1<<25)|(1<<26)
    jnz domain_stop
    mov al, 'K'
    out 0xe9, al
    jmp install_paging_root

%include "memory/paging_root.inc"
%include "cpu/early_tables.inc"

section .text
; La lista y las PGs proceden del enlace, no de memoria de CPL3.
domain_map:
    lea rax, [guest_idt]
    mov rbx, H
    sub rax, rbx
    add rax, r14
    or al, 1
    bts rax, 63
    mov [paging_pt+12*8], rax
    ; Retirar la plantilla antigua antes de publicar.
    mov qword [client_pd+16], 0
    lea rdi, [guest_pts]
    xor eax, eax
    mov ecx, 48*512
    rep stosq
    lea r8, [guest_pts]
    mov r9, r8
    sub r9, rbx
    add r9, r14
    lea r10, [client_pd]
    lea rsi, [guest_desc]
    mov r11d, 6
.segment:
    lodsq
    mov rdi, rax                    ; primer indice de pagina virtual
    lodsq
    sub rax, rbx
    add rax, r14
    mov rdx, rax                    ; marco inicial
    lodsq
    mov rcx, rax
    lodsq
    or rdx, rax                     ; U, P y RW/NX segun la tabla fija
.page:
    mov rax, rdi
    shr rax, 9
    cmp eax, 48
    jae domain_stop
    mov r12, rax
    shl r12, 12
    lea r12, [r12+r9+7]
    mov [r10+rax*8], r12
    cmp qword [r8+rdi*8], 0
    jne domain_stop
    mov [r8+rdi*8], rdx
    add rdx, PAGE
    inc rdi
    loop .page
    dec r11d
    jnz .segment
    call nic_cpu_maps
    mov cr3, r13
    jmp install_early_tables

wake_fault:
    call nic_grant
    mov rax, cr0
    and eax, ~12
    or eax, 2
    mov cr0, rax
    mov rax, cr4
    or eax, 0x600
    mov cr4, rax
    fninit
    ldmxcsr [mxcsr]
    mov ax, 0x10
    mov ss, ax
    mov al, 'U'
    out 0xe9, al
    push 0x1b
    mov eax, USER_STACK_TOP
    push rax
    push 2
    push 0x23
    mov eax, USER_ENTRY
    push rax
    mov edi, WAD_VA
    mov esi, WAD_BYTES
    iretq

guest_ud:
    mov rax, [rsp]
    mov [seen_rip], rax
    mov rax, [rsp+8]
    mov [seen_cs], rax
    call nic_revoke
    mov al, 'T'
    out 0xe9, al
    jmp halt
guest_pf:
    mov rax, cr2
    mov [seen_cr2], rax
    mov rax, [rsp+8]
    mov [seen_rip], rax
    call nic_revoke
    mov al, 'P'
    out 0xe9, al
    jmp halt
domain_stop:
    cmp qword [nic_phase], 0
    je .stop
    mov eax, 0x80003004
    call pci_read
    and ax, ~4
    out dx, ax
.stop:
    mov al, '!'
    out 0xe9, al
halt:
    cli
    hlt
    jmp halt

%include "nic_guard.inc"
section .pair progbits alloc write align=8
mxcsr: dd 0x1f80
align 8, db 0
seen_rip: dq 0
seen_cs: dq 0
seen_cr2: dq 0
%include "guest_plan.inc"
nic_phase: dq 0
initial_command: dq 0
granted_command: dq 0
final_command: dq 0
last_ack: dq 0

section .gates progbits alloc noexec align=4096
guest_idt:
%macro probe_gate 1
    dw %1-_start,8
    db 0,0x8e
    dw 0x8000
    dd 0xffffffff,0
%endmacro
%assign vector 0
%rep 256
%if vector == 6
    probe_gate guest_ud
%elif vector == 14
    probe_gate guest_pf
%else
    probe_gate domain_stop
%endif
%assign vector vector+1
%endrep

section .guest_pts nobits alloc write align=4096
guest_pts: resb 48*4096
%include "entry/requests.inc"
%include "memory/boot_stack.inc"

section .guest_code progbits alloc noexec align=4096
guest_code: incbin "segment-0.bin"
times ((4096-($-$$)) & 4095) db 0
section .guest_const progbits alloc noexec align=4096
guest_const: incbin "segment-1.bin"
times ((4096-($-$$)) & 4095) db 0
section .guest_data progbits alloc write noexec align=4096
guest_data: incbin "segment-2.bin"
section .guest_bss nobits alloc write align=1
resb DATA_MAP_BYTES-DATA_FILE_BYTES
section .guest_stack nobits alloc write align=4096
guest_stack: resb STACK_MAP_BYTES
section .guest_wad progbits alloc noexec align=4096
guest_wad: incbin "freedoom.wad"
times ((4096-($-$$)) & 4095) db 0

section .nic_state nobits alloc write align=4096
nic_state:
nic_dte: resb 8192
nic_pt: resb 4096
nic_cmd: resb 4096
nic_ack: resb 4096
nic_arena: resb 14*4096
nic_arena_end:
