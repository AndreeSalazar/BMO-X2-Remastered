; Solo supervisor. La direccion del contexto no se acepta como argumento.
; Hueco tras IDTR y antes de TSS. Escribe solo el BSP con IF=0.
section .ipc progbits alloc write align=8
space_due: dq 0
space_waits: dq 0
space_ok: dq 0
space_late: dq 0
space_cancel: dq 0
overlap: dq 0
discarded: dq 0
quota_denied: dq 0
resumed: dq 0
rx_abort: dq 0
space_reply: db 0
credits: db 0
ledger_end:
; Ultimos ocho bytes antes de la TSS. Solo AMD-Vi escribe tras el arranque.
align 8, db 0
dma_receipt: dq 0
section .pair progbits alloc write align=16
; Inventario privado. VA fijas, PA descubiertas antes de publicar CR3.
lapic_pa: dq 0
hpet_pa: dq 0
iommu_pa: dq 0
bar_pa: dq 0
ioapic_pa: dq 0
rsdp_pa: dq 0
xsdt_pa: dq 0
madt_pa: dq 0
ivrs_pa: dq 0
hpet_table: dq 0
pci_device: dd 0
pci_amd: dd 0
irq_line: db 0
irq_bit: db 0
iso_map: dw 0
iso_seen: dw 0
bsp_seen: db 0
bsp_id: db 0
hpet_id: dd 0
align 8, db 0
spin_probe: db 3
generation: db 1
owner: db 1
closed: db 0
waiting: db 0
full: db 0
reason: db 0
silent: db 0
tx: dq 0x10004
rx: dq 0x10005
cancel_grant: dq 0x10006
mail: dq 0
sent: dq 0
received: dq 0
denied: dq 0
blocked: dq 0
timeouts: dq 0
cancelled: dq 0
irq_count: dq 0
ticks: dq 0
due: dq 0
turns: dq 0
spurious: dq 0
expired: dq 0
last_fault: dq 0
; Una epoca por WAIT y una sola resolucion bajo IF=0.
ticket: dq 0
wait_words: dq 0
external: dq 0
stale: dq 0
late: dq 0
slices: dq 0
rescues: dq 0
last_tick: dq 0
watch_due: dq 0
period: dq 0
preempt_driver: dq 0
preempt_reader: dq 0
driver_budget: dq 0
reader_budget: dq 0
paused: dd 0
samples: times 3 dd 0
calibrating: db 1
lost: db 0
late_reply: db 0
align 8, db 0
saved_pt: times 6 dq 0
align 16, db 0
%macro clean 0
    dw 0x37f
    times 22 db 0
    dd 0x1f80
    times 484 db 0
%endmacro
driver_fx: clean
%ifdef INPUT_UNIFIED
; Dos canales. Limite de vida y prestamo por instancia.
reader_fx_addr equ reader_fx
%ifdef INPUT_APPS
service_slots: times 9 dd 0
align 8, db 0
service_view: dq 0
%else
service_slots: times 4 dq 0
%endif
active_service: dq 0
service_due: dq 0
%elifdef INPUT_DESK
reader_fx_addr equ reader_fx
%else
reader_fx: clean
%endif
align 16, db 0
idt:
%assign n 0
%macro gate 2
%if n == 39 || (n >= 41 && n <= 43) || n == 47 || n == 48 || n == 49 || n == 63
%ifdef INPUT_PROBE13
    dw %1-aux_begin+(AUX_FRAME-48)*PAGE,8
    db %2,0x8e
    dw 0x8003
%elifdef INPUT_APPS
    dw %1-aux_begin+(AUX_FRAME-32)*PAGE,8
    db %2,0x8e
    dw 0x8002
%else
    dw %1-aux_begin+(AUX_FRAME-16)*PAGE,8
    db %2,0x8e
    dw 0x8001
%endif
%else
    dw %1-_start,8
    db %2,0x8e
    dw 0x8000
%endif
    dd 0xffffffff,0
%endmacro
%rep 64
%if n == 47
    gate ghost_slave,3
%elif n == 39
    gate ghost_master,3
%elif n == 49
    gate timer_irq,3
%elif n == 48
    gate watch_irq,3
%elif n == 63
    gate ghost_apic,3
%elif (n >= 41 && n <= 43)
    gate device_irq,3
%elif n == 6
    gate driver_trap,0
%elif n == 13 || n == 12 || n == 17
    gate client_error,0
%elif n == 0 || n == 16 || n == 19
    gate client_fault,0
%elif n == 14
    gate page_fault,1
%elif n == 8
    gate domain_stop,2
%else
    gate domain_stop,0
%endif
%assign n n+1
%endrep
driver_limit:
    incbin "driver.bits"
%ifndef INPUT_APPS
reader_limit:
    incbin "reader.bits"
%endif
resume_end:
%ifdef INPUT_BRIDGE
bridge_selector: dd 0
bridge_window: dd 0
%endif
%ifdef INPUT_PROBE12
remote_root: dq 0
remote_ready: dd 0
remote_done: dd 0
%endif
state_end:
global idt
section .payload progbits alloc noexec align=4096
incbin "driver.bin",0,4096
times 4096 db 0
incbin "driver.bin",4096
times 12288-($-$$) db 0
; Marco 15 RW/NX durante la entrega. El inventario completa el RID.
section .commands progbits alloc noexec write align=4096
commands:
; Una invalidacion y un Completion Wait con Store por lote.
; El inventario completa el destino fisico bajo 4 GiB antes de CR3.
dq 0x2000000000000000,0
dq 0x1000000000000000,32
%assign tail 64
%rep 3
    dq 0x3000000100000000,0x1000
    dq 0x1000000000000000,tail
    %assign tail tail+32
%endrep
times 4096-128 db 0
section .reader progbits alloc noexec align=4096
%ifdef INPUT_APPS
; RX en dos hojas. Pila y reserva de cuarentena no cambian de marco.
incbin "reader.bin",0,PAGE
times 2*PAGE db 0
incbin "reader.bin",PAGE
times 3*PAGE+0xc00-($-$$) db 0
reader_limit:
incbin "reader.bits"
times 4*PAGE-($-$$) db 0
service_pool: times 18*PAGE db 0
%else
incbin "reader.bin"
times 12288-($-$$) db 0
%ifdef INPUT_UNIFIED
service_pool: times 4*PAGE db 0
%endif
%endif
