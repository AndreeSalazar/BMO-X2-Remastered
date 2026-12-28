; BSP, sin CPL3 salvo CPU_ACTIVE. DF=IF=0 en todo el perfil. Solo diagnostico sin concesiones.
bits 64
default rel
%define PAGE 4096
%ifdef CPU_BRANCH
    %define ROWS 20
%elifdef CPU_AP
    %define ROWS 17
%elifdef CPU_SURVEY
    %define ROWS 14
%elifdef USB_B
    %define ROWS 23
    %ifdef FENCE
        %define FRAMES 10
    %else
        %define FRAMES 46
    %endif
%else
    %define ROWS 19
    %define FRAMES 9
%endif
%define COLS 32
%define FB_WIDTH (COLS*16)
%define FB_HEIGHT (ROWS*24)
%include "entry/limine.inc"
%include "entry/requests.inc"
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [base_revision+16], 0
    jne blind
    mov rax, [framebuffer_response]
    test rax, rax
    jz blind
    cmp qword [rax+8], 0
    je blind
    mov rax, [rax+16]
    test rax, rax
    jz blind
    mov rax, [rax]
    test rax, rax
    jz blind
    cmp qword [rax+LimineFramebuffer.width], FB_WIDTH
    jb blind
    cmp qword [rax+LimineFramebuffer.height], FB_HEIGHT
    jb blind
    cmp word [rax+LimineFramebuffer.bpp], 32
    jne blind
    cmp dword [rax+LimineFramebuffer.memory_model], 0x08100801
    jne blind
    cmp word [rax+LimineFramebuffer.green_shift], 0x0808
    jne blind
    cmp byte [rax+LimineFramebuffer.blue_shift], 0
    jne blind
    mov rdx, [rax+LimineFramebuffer.pitch]
    cmp rdx, FB_WIDTH*4
    jb blind
    cmp rdx, 0x100000
    ja blind
    test dl, 3
    jnz blind
    mov rdi, [rax+LimineFramebuffer.address]
    test rdi, rdi
    jz blind
    imul rcx, rdx, FB_HEIGHT
    add rcx, rdi
    jc blind
    mov [fb], rdi
    mov [stride], rdx
    jmp inventory
blind:
    mov al, 'F'
halt:
    out 0xe9, al
.idle:
    hlt
    jmp .idle

%ifdef CPU_ACTIVE
section .aux progbits alloc exec nowrite align=1
%endif
%include "metal/acpi.inc"
section .text
%ifdef CPU_SURVEY
%include "cpu/amd/ryzen_5_5600x/diagnostics/survey.inc"
%else
%include "metal/prt.inc"
%include "metal/paging.inc"
%include "metal/devices.inc"
%include "metal/branch.inc"
%include "metal/irq.inc"
%include "metal/display.inc"
code_end:

section .data align=8
fb: dq 0
stride: dq 0
old_root: dq 0
closed_root: dq 0
tables:
ivrs: dq 0
madt: dq 0
mcfg: dq 0
fadt: dq 0
ecam: dq 0
unit: dq 0
gdt: dq 0, 0x00af9b000000ffff
gdtr: dw 15
    dq gdt
idtr: dw 32*16-1
    dq gates
; Las 15 filas numericas se imprimen como dos palabras de 32 bits.
results:
stage: dd 1
profile: dd 0
live_efr: dq 0
control: dq 0
io_version: dd 0, 0
branch_a: times 4 dd 0
branch_b: times 4 dd 0
windows: times 2 dd 0
acs_ports: times 2 dd 0
master: times 2 dd 0
limits: times 2 dd 0
irq_flags: times 2 dd 0
routes: times 2 dq 0
%ifdef USB_B
bme_mask: dd 0
gap_mask: dd 0
pending_mask: dd 0
unknown_mask: dd 0
seen_mask: dd 0
flr_mask: dd 0
%ifdef FENCE
sealed_mask: dd 0
reset_count: dd 0
%else
table_pages: dd 0
denied_count: dd 0
%endif
%endif
results_end:
pending: times 8 dd 0
candidates: db 32,33,34,35,37,38,39,36
; Offset de dispositivo, _ADR, paquete, nombre del paquete.
prt_a: dd 13668,0x10003,5311,'AR03'
prt_b: dd 9000,0x80001,4365,'AR14'
%include "metal/profiles.inc"
%include "metal/font.inc"
%ifdef USB_B
%include "usb_b/state.inc"
%endif
state_end:

section .bss align=4096
gates: resb PAGE
guard: resb PAGE
stack: resb PAGE
stack_top:
root: resb PAGE
pdpt: resb PAGE
pd: resb PAGE
pt: resb PAGE
%ifdef USB_B
%ifndef FENCE
dte_pool: resb 36*PAGE
%endif
section .aux progbits alloc exec nowrite align=16
%include "usb_b/members.inc"
%ifdef FENCE
%include "quarantine/group.inc"
%include "quarantine/recover.inc"
%else
%include "usb_b/prepare.inc"
%endif
aux_end:
%endif
%endif
