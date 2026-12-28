; Estado privado de un BSP. Solo actualizable con IF=DF=0.
section .pair progbits alloc write align=16
domain_handle: dq 0
factory_meta: dq META_FACTORY
owner: dq 0
current_top: dq H+4*PAGE
pool_pa: dq 0
pool_source: dq 0
deadline: dq 0
session_end: dq 0
created: dq 0
dropped: dq 0
sent: dq 0
answered: dq 0
discarded: dq 0
rejected: dq 0
pressure: dq 0
faults: dq 0
expired: dq 0
fault_va: dq 0
ticks: dq 0
rescues: dq 0
slots: times 2*Slot_size db 0
rsdp_pa: dq 0
xsdt_pa: dq 0
madt_pa: dq 0
ivrs_pa: dq 0
hpet_table: dq 0
hpet_pa: dq 0
ioapic_pa: dq 0
lapic_pa: dq 0
last_tick: dq 0
watch_due: dq 0
samples: times 3 dd 0
period: dq 0
hpet_id: dd 0
iso_seen: dw 0
iso_map: dw 0
bsp_id: db 0
bsp_seen: db 0
calibrating: db 1
lost: db 0
state_end:
    align 16, db 0
fx_base:
    dw 0x37f
    times 22 db 0
    dd 0x1f80
    times 4*512-28 db 0
fx_end:
page_faults: dq 0
fault_code: dq 0
data_end:

section .payload progbits alloc noexec align=4096
incbin "manager.bin"
times PAGE-($-$$) db 0
times PAGE db 0
incbin "worker.bin"
times 3*PAGE-($-$$) db 0
section .gates progbits alloc noexec align=4096
%macro service_gate 2
    dw %1-_start,8
    db %2,0x8e
    dw 0x8000
    dd 0xffffffff,0
%endmacro
%assign vector 0
%rep 256
%if vector == 48
    service_gate watch_irq,3
%elif vector == 49
    service_gate timer_irq,3
%elif vector == 63
    service_gate ghost_irq,3
%elif vector == 14
    service_gate service_page,1
%elif vector == 8
    service_gate domain_stop,2
%elif vector == 12 || vector == 13 || vector == 17
    service_gate service_error,0
%elif vector == 0 || vector == 6 || vector == 16 || vector == 19
    service_gate service_fault,0
%else
    service_gate domain_stop,0
%endif
%assign vector vector+1
%endrep
