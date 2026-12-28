; Sonda cerrada del inventario. BSP, IF=0, DF=0, sin llamadas ni retornos.
; No recibe datos CPL3. Ninguna direccion de la captura sirve como puntero.
bits 64
default rel
%include "entry/requests.inc"
%define PAGE 4096
%define COUNT 39
%define PAGES 36
%define EXE_PA 8
%define EXE_VA 16
%define SLOT_PARENT 2
%define SLOT_KIND 3
%define SLOT_IRQ 4
%define SLOT_MAX 5
%define SLOT_USED 6
%define SPECIAL_ID 4
%define SPECIAL_RID 5
%define SPECIAL_TYPE 7
extern stack_top
section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    mov al, 'E'
    cmp qword [base_revision+16], 0
    jne stop
    mov rsi, [executable_address_response]
    test rsi, rsi
    jz stop
    lea rbx, [_start]
    cmp [rsi+EXE_VA], rbx
    jne stop
    mov rbp, [rsi+EXE_PA]
    test bp, PAGE-1
    jnz stop
    cmp rbp, 0x100000
    jb stop
    mov edx, 0x100000000-38*PAGE
    cmp rbp, rdx
    ja stop
    cmp byte [count], COUNT
    jne stop
    mov dl, [efr+4]
    and dl, 0xc0
    cmp dl, 0xc0
    je group_scan
stop:
    out 0xe9, al
.halt:
    hlt
    jmp .halt

%include "ryzen/groups.inc"
%include "ryzen/routes.inc"
%include "ryzen/tables.inc"

section .data align=8
snapshot:
efr equ snapshot
count equ snapshot+8
ids equ snapshot+9
special equ snapshot+12
rows equ snapshot+36
    incbin "snapshot.bin"
gsi_base equ rows+COUNT*8
gsi equ gsi_base+1
align 8, db 0
masks: times 2 dq 0
sources: times 3 dw 0
pins: times 8 db 0
roots: times COUNT db 0
usb_roots: times 2 db 0
pages: times 8 db 1
align 8, db 0
bases: times 8 dq 0
state_end:
section .bss align=4096
tables: resb PAGES*PAGE
