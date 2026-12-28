section .data align=8
fb: dq 0
stride: dq 0
timed_started: dq 0
timed_issued: dq 0
timed_ended: dq 0
stage: db 0
align 4, db 0
results:
    dd 0,0,0,0
    dd 1,NSAMPLES
    times 12 dd 0
    dd JOBS,TOTAL
%ifdef AMD_REST
rest_results: times 6 dd 0
%endif
printed_widths: db 5,10,11
timed_widths:
    times TIMED_REPEAT db 5,10,11,5,11,10,10,5,11,10,11,5,11,5,10,11,10,5
%macro timing_row 1
%%start: db %1
    times COLS-($-%%start) db ' '
%endmacro
panel:
    timing_row 'BMO-X2_R / MASTER RYZEN'
    timing_row 'CPUID AMD / TSC HEX'
    timing_row 'BSP / ALTA   -------- --------'
    timing_row 'CPU / FUENTE -------- --------'
    timing_row 'SMT / MUESTR -------- --------'
    timing_row '5 P50 / P99  -------- --------'
    timing_row '10 P50 / P99 -------- --------'
    timing_row '11 P50 / P99 -------- --------'
    timing_row 'ESP 5 50/99  -------- --------'
    timing_row 'ESP 10 50/99 -------- --------'
    timing_row 'ESP 11 50/99 -------- --------'
    timing_row 'BLOQ / SUMA  -------- --------'
%ifdef AMD_REST
    timing_row 'NATIVO / NAP -------- --------'
    timing_row 'RACE / VACIO -------- --------'
    timing_row 'PAUSE / MOD  -------- --------'
    timing_row 'REPOSO ACOTADO / SIN IRQ'
%else
    timing_row 'RESERVA ACTIVA / SIN IRQ'
%endif
    timing_row 'PARADA / REVISAR'
complete: timing_row 'FIN / SIN USB AUDIO DMA'
%ifdef AMD_REST_MODEL
virtual_title: timing_row 'QEMU / MODELO DE CARRERA'
%else
virtual_title: timing_row 'QEMU / SOLO CORRECCION / HEX'
%endif
%include "metal/font.inc"
; Pie de la pila de arranque, unico escritor BSP. Las llamadas
; usan la cima; el registro y el ordenamiento no amplian la reserva.
timed_bank equ boot_stack
timed_sorted equ timed_bank+ROUNDS*8
%if ROUNDS*8+NSAMPLES*4 > PAGE-512
    %error "registro invade pila BSP"
%endif
