; Solo prefijos antes del estado privado en las paginas 1..4.
slots:
times TOP db 0
old_root: dq 0
fb: dq 0
stride: dq 0
madt: dq 0
hpet_table: dq 0
clock_ready: dd 0
mp_mask: dd 0
results:
stage: dd 1
status_copy: dd 0
mask: dd 0
period_fs: dd 0
ready_bits: dd 0
final_bits: dd 0
first_a: dd 0
first_b: dd 0
last_a: dd 0
last_b: dd 0
calls_a: dd 0
calls_b: dd 0
ticks_a: dd 0
ticks_b: dd 0
ipi_a: dd 0
ipi_b: dd 0
acpi_id: dd 0
mmio_id: dd 0
clock_step: dd 0
clock_value: dd 0
results_end:
times PAGE*2-SLOT_BASE-($-slots) db 0
panel:
    db ' BMO-X2_R / RYZEN 5 5600X       '
    db ' SONDA 04B / MASTER + RUST / HEX'
    db ' FASE ESTADO -------- --------  '
    db ' MADT HPET   -------- --------  '
    db ' ALTA BAJA   -------- --------  '
    db ' SUMA 1 A B  -------- --------  '
    db ' SUMA 2 A B  -------- --------  '
    db ' CALLS A B   -------- --------  '
    db ' TICKS A B   -------- --------  '
    db ' IPI WAIT    -------- --------  '
    db ' ACPI MMIO   -------- --------  '
    db ' PASO DATO   -------- --------  '
    db ' CPL3 / 2 SERVICIOS / SIN DMA   '
    db ' PARADA / REVISAR FASE          '
complete: db ' FIN / RUST 126 LOTES OK        '
%if ($-panel) > SLOT_BASE || (results_end-results) != (ROWS-4)*8
    %error "panel invade el estado privado o faltan datos"
%endif
times PAGE*3-SLOT_BASE-($-slots) db 0
%include "metal/font.inc"
state_end:
section .bss align=4096
    resb 8*PAGE
