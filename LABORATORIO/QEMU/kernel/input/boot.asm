; Entrada de integracion solo Q35. Una CPU. Sin HHDM tras publicar CR3.
bits 64
default rel
%define INPUT_PAIR 1
; La 13 reserva 36 paginas. Q35 directo solo publica la primera.
%ifdef INPUT_PROBE13
    %define DTE_EXTRA 35
%elifdef INPUT_BRIDGE
    %define DTE_EXTRA 3
%else
    %define DTE_EXTRA 0
%endif
%ifdef INPUT_APPS
    %define INPUT_UNIFIED 1
    %define AUX_FRAME 41
    %define POOL (H+23*4096)
    %define reader_fx (stack_bottom+512)
    %define blank_fx stack_bottom
%elifdef INPUT_UNIFIED
    %define AUX_FRAME 29
    %define POOL (H+25*4096)
    %define reader_fx (stack_bottom+512)
    %define blank_fx stack_bottom
%else
    %define AUX_FRAME (22+DTE_EXTRA)
%endif
%define INPUT_FRAMES (AUX_FRAME+1)
%define H 0xffffffff80000000
%define APIC (H+15*4096)
%define HPET (H+16*4096)
%define driver_bits (driver_limit+4)
%ifdef INPUT_APPS
    %define reader_bits abs 0x401c04
%else
    %define reader_bits (reader_limit+4)
%endif
%define QUANTUM 625000
%define DEADLINE (8*QUANTUM)
; Ventana de estado compacta. Solo despues de salvar el RBP del cliente.
%ifdef INPUT_UNIFIED
    %define hot(x) rbp+(x-tx-112)
    %macro hot_base 0
        lea rbp, [tx+112]
    %endmacro
    %macro status 1
        push byte %1
        pop rax
    %endmacro
%else
    %define hot(x) x
    %macro hot_base 0
    %endmacro
    %macro status 1
        mov rax, %1
    %endmacro
%endif
%ifdef INPUT_PROBE12
    %define INPUT_UNIFIED 1
    %include "entry/q35.inc"
    %undef INPUT_UNIFIED
%elifdef INPUT_DESK
    %ifdef INPUT_BRIDGE
        %error "Escritorio exclusivo de Q35 directo"
    %endif
    ; Entrada compacta sin marca y comprobacion de los 23 marcos.
    %define INPUT_UNIFIED 1
    %include "entry/q35.inc"
    %undef INPUT_UNIFIED
    %define reader_fx (stack_bottom+512)
%else
    %include "entry/q35.inc"
%endif
%include "memory/domain.inc"
%include "time/device_irq.inc"
%include "input/gate.inc"
%include "input/transfer.inc"
%include "input/lifetime.inc"
%include "input/schedule.inc"
%ifdef INPUT_APPS
%include "apps/gate.inc"
%elifdef INPUT_UNIFIED
%include "unified/gate.inc"
%elifdef INPUT_BRIDGE
%include "input/route.inc"
%endif
%ifdef INPUT_DESK
    %include "live/video.inc"
%endif
%ifdef INPUT_PROBE12
%include "input/remote.inc"
%endif
critical_end:
section .aux progbits alloc exec nowrite align=16
aux_begin:
%include "input/clock.inc"
%include "input/irq.inc"
%include "input/acpi.inc"
%include "input/pci.inc"
%ifdef INPUT_PROBE15
%include "input/branch15.inc"
%else
%include "input/reset.inc"
%endif
%include "input/queue.inc"
%ifdef INPUT_APPS
    %include "live/video.inc"
    %include "live/scanline.inc"
%endif
%ifdef INPUT_DESK
    %include "live/scanline.inc"
%endif
%ifdef INPUT_PROBE15
; Una sola baja, sin reconstruir el lector ni reabrir el dominio.
reader_loss:
    cmp byte [owner], 2
    jne domain_stop
    jmp domain_fault
rebuild_reader:
    jmp terminal
%else
%include "input/rebuild.inc"
%endif
%ifdef INPUT_UNIFIED
%ifndef INPUT_APPS
%include "input/route.inc"
%endif
%endif
aux_end:
%include "entry/requests.inc"
%include "memory/boot_stack.inc"
%include "input/state.inc"
%ifdef INPUT_PROBE15
section .pair
branch_records: times 5 dd 0
branch_pass: dd 0
branch_end:
%endif
