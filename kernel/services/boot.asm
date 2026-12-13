; Banco de procesos AMD/Q35. Reutiliza la entrada del perfil USB sin su dominio.
bits 64
default rel
%define H 0xffffffff80000000
%define APIC (H+13*4096)
%define HPET (H+14*4096)
%define FX (H+4096+1024)
%define POOL (H+17*4096)
%define QUANTUM 625000
%define META_FACTORY 0x010300
%define META_CHANNEL 0x071000
%define META_REPLY 0x012000
struc Slot
    .token: resq 1
    .meta: resq 1
    .reply: resq 1
    .worker: resq 1
    .full: resq 1
    .word: resq 1
    .started: resq 1
    .epoch: resq 1
endstruc

%include "entry/q35.inc"
domain_map:
    jmp inventory
%include "services/switch.inc"
%include "services/gate.inc"
%include "services/recover.inc"
critical_end:
section .aux progbits alloc exec nowrite align=16
%include "input/clock.inc"
; La salida de MADT salta al mapa de marcos de este perfil.
%define find_usb map_services
%include "input/acpi.inc"
%undef find_usb
%include "services/map.inc"
aux_end:
%include "entry/requests.inc"
%include "memory/boot_stack.inc"
%include "services/state.inc"
