; Entrada de integracion solo Q35. Una CPU. Sin HHDM tras publicar CR3.
bits 64
default rel
%define INPUT_PAIR 1
; Unicamente el perfil de puente Q35 tiene cuatro paginas de DTE.
%ifdef INPUT_BRIDGE
    %define DTE_EXTRA 3
%else
    %define DTE_EXTRA 0
%endif
%define AUX_FRAME (22+DTE_EXTRA)
%define INPUT_FRAMES (AUX_FRAME+1)
%define H 0xffffffff80000000
%define APIC (H+15*4096)
%define HPET (H+16*4096)
%define driver_bits (driver_limit+4)
%define reader_bits (reader_limit+4)
%define QUANTUM 625000
%define DEADLINE (8*QUANTUM)
%include "entry/q35.inc"
%include "memory/domain.inc"
%include "time/device_irq.inc"
%include "input/gate.inc"
%include "input/transfer.inc"
%include "input/lifetime.inc"
%include "input/schedule.inc"
%ifdef INPUT_BRIDGE
%include "input/route.inc"
%endif
critical_end:
section .aux progbits alloc exec nowrite align=16
aux_begin:
%include "input/clock.inc"
%include "input/irq.inc"
%include "input/acpi.inc"
%include "input/pci.inc"
%include "input/reset.inc"
%include "input/queue.inc"
%include "input/rebuild.inc"
aux_end:
%include "entry/requests.inc"
%include "memory/boot_stack.inc"
%include "input/state.inc"
