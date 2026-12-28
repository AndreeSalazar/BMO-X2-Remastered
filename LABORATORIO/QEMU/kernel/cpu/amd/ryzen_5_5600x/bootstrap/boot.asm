; Ensayo MP aislado. Un solo escritor del directorio y una pila por LAPIC.
; Entrada Limine sin retorno. Solo AMD_LOCAL abre IF al dormir o ejecutar tareas.
bits 64
default rel
%define PAGE 4096
%define THREADS 12
%define H 0xffffffff80000000
%ifdef AMD_TIMING
    %include "entry/limine.inc"
%endif
%ifdef AMD_BOARD
%include "cpu/amd/ryzen_5_5600x/services/entry.inc"
%else
section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 4
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x95a67b819a1b857e, 0xa0b61b723b6a73e0, 0
response: dq 0
%ifdef AMD_LOCAL
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x71ba76863cc55f63, 0xb2644a48c516a487, 0
exec_response: dq 0
%endif
%ifdef AMD_TIMING
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x9d5827dcd881dd75, 0xa3148604f6fab11b, 0
timed_framebuffer: dq 0
%endif
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62

section .text
global _start
_start:
    cli
    cld
    lea rsp, [stack_top]
    cmp qword [revision+16], 0
    jne reject
%ifdef AMD_TIMING
    call timing_display
%endif
    mov rsi, [response]
    test rsi, rsi
    jz reject
    test sil, 7
    jnz reject
    cmp rsi, -32
    ja reject
    cmp qword [rsi], 0
    jne reject
    cmp dword [rsi+8], 0
    jne reject
    cmp qword [rsi+16], THREADS
    jne reject
    mov eax, [rsi+12]
%ifdef AMD_MASTER
    test eax, eax
    jnz reject
%else
    cmp eax, THREADS
    jae reject
%endif
    mov [leader], eax
    mov rsi, [rsi+24]
    test rsi, rsi
    jz reject
    test sil, 7
    jnz reject
    cmp rsi, -96
    ja reject
    lea rdx, [directory]
    xor ecx, ecx
    xor ebp, ebp
.check:
    mov rdi, [rsi+rcx*8]
    test rdi, rdi
    jz reject
    test dil, 7
    jnz reject
    cmp rdi, -32
    ja reject
    mov eax, [rdi+4]
    cmp eax, THREADS
    jae reject
.unique:
    bts ebp, eax
    jc reject
    cmp eax, [leader]
    je .save
    cmp qword [rdi+16], 0
    jne reject
.save:
    mov [rdx+rax*8], rdi
    inc ecx
    cmp ecx, THREADS
    jb .check
    cmp ebp, 0xfff
    jne reject
    ; Prevalidar CPUID del BSP antes de liberar cualquier AP.
    mov eax, [leader]
    mov rdi, [rdx+rax*8]
    jmp sample
reject:
    mov al, 'N'
    jmp publish
%endif

%ifdef AMD_MASTER
%include "cpu/amd/ryzen_5_5600x/identity/profile.inc"
%endif
%ifdef AMD_LOCAL
%include "cpu/amd/ryzen_5_5600x/local/layout.inc"
%endif
%include "cpu/amd/ryzen_5_5600x/topology/topology.inc"
%ifdef AMD_LOCAL
%include "cpu/amd/ryzen_5_5600x/local/map.inc"
%include "cpu/amd/ryzen_5_5600x/local/tables.inc"
%ifdef AMD_PAIR
%include "cpu/amd/ryzen_5_5600x/pair/entry.inc"
%include "cpu/amd/ryzen_5_5600x/local/timer.inc"
%include "cpu/amd/ryzen_5_5600x/pair/context.inc"
%include "cpu/amd/ryzen_5_5600x/pair/gate.inc"
%else
%include "cpu/amd/ryzen_5_5600x/local/traps.inc"
%include "cpu/amd/ryzen_5_5600x/local/timer.inc"
%include "cpu/amd/ryzen_5_5600x/local/switch.inc"
%include "cpu/amd/ryzen_5_5600x/local/coherence.inc"
%endif
%endif
%ifdef AMD_PAIR
%include "cpu/amd/ryzen_5_5600x/pair/memory.inc"
%elifdef AMD_MASTER
%include "cpu/amd/ryzen_5_5600x/smp/master.inc"
%include "cpu/amd/ryzen_5_5600x/smp/worker.inc"
%else
%include "cpu/amd/ryzen_5_5600x/diagnostics/work.inc"
%endif
%ifdef AMD_TIMING
%include "cpu/amd/ryzen_5_5600x/diagnostics/timing.inc"
%endif
code_end:

section .data align=8
leader: dd 0
status: dd 0
directory: times THREADS dq 0
%ifdef AMD_LOCAL
global root_pa
root_pa: dq 0
%ifdef AMD_BOARD
%include "cpu/amd/ryzen_5_5600x/services/state.inc"
%else
times SLOT_BASE-168-($-$$) db 0
slots:
section .bss align=4096
second_slot: resb 11*PAGE
%endif
root: resb PAGE
pdpt: resb PAGE
pd: resb PAGE
pt: resb PAGE
%ifdef AMD_PAIR
low_a: resb 3*PAGE
root_b: resb PAGE
low_b: resb 3*PAGE
%endif
end_slots:
%ifdef AMD_BOARD
stack_top equ slots+TOP
%else
stack_top equ second_slot
%endif
%else
section .bss align=4096
boot_stack: resb PAGE
stack_top:
slots: resb THREADS*PAGE
end_slots:
%ifdef AMD_TIMING
%include "cpu/amd/ryzen_5_5600x/diagnostics/timing_data.inc"
%endif
%endif

%ifdef AMD_PAIR
section .client progbits alloc noexec nowrite align=4096
user_image: incbin "pair.bin"
user_end:
section .stacks nobits alloc noexec write align=4096
stack_a: resb PAGE
stack_b: resb PAGE
section .policy progbits alloc exec nowrite align=4096
%include "cpu/amd/ryzen_5_5600x/pair/channel.inc"
%include "cpu/amd/ryzen_5_5600x/pair/barrier.inc"
%ifdef AMD_BOARD
%include "metal/acpi.inc"
%include "cpu/amd/ryzen_5_5600x/services/board.inc"
%include "metal/display.inc"
%define CPU_IPI 1
%undef TARGET
%include "cpu/amd/ryzen_5_5600x/diagnostics/master_ap.inc"
prepare_map:
    mov rdi, [directory]
    jmp sample
%endif
%ifdef AMD_SURFACE
%include "cpu/amd/ryzen_5_5600x/pair/surface.inc"
%endif
policy_end:
%ifdef AMD_SURFACE
section .surface nobits alloc noexec write align=4096
surface_page: resb PAGE
%endif
%endif
