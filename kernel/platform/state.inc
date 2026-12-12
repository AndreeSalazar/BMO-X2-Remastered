; Limine base 4. El RSDP es virtual. Los enlaces de XSDT son fisicos.
section .requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 4
%macro request 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq %2, %3, 0
%1: dq 0
%endmacro
request framebuffer_response, 0x9d5827dcd881dd75, 0xa3148604f6fab11b
request executable_address_response, 0x71ba76863cc55f63, 0xb2644a48c516a487
request direct_response, 0x48dcf1cb8ad2b852, 0x63984e959a98244b
request memory_response, 0x67cf3d9d378a806f, 0xe304acdfc50c3c62
request rsdp_response, 0xc5e77b6b397e7b43, 0x27637845accdcf3c
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62

section .state
row: dq 0
stride: dq 0
lapic_pa: dq 0
madt_size: dq 0
; Token de 64 bits, propietario 1, objeto 4/5, derecho exclusivo y reservados.
snapshot_grant: dq 0x10004, 0x40401
timer_grant: dq 0x10005, 0x20501
owner: dq 1
ticks: dq 0
saved_svr: dd 0
saved_timer: dd 0
saved_div: dd 0
armed: dd 0
saved_lint: dd 0
delivered: dd 0
pm_port: dd 0
pm_start: dd 0
samples: times 8 dd 0
period: dd 0
cancel_left: dd 0
wakeups: dd 0
attempts: dd 0
hpet_found: dd 0
watch_ready: dd 0
rescues: dd 0
watch_live: dd 0
old_config: dq 0
old_route: dq 0
old_compare: dq 0
old_control: dq 0
watch_deadline: dq 0

retries: dd 0
last_retry: dd 0
peer_done: dd 0
align 16, db 0
peer_fx: times 512 db 0

; Bloque sin carga en el hueco de estado. peer_fx queda libre al retirar B.
section .scratch nobits alloc write align=16
worker_fx: resb 512
frame_a: resq 20
frame_b: resq 20
prior_peer: resq 3
switches: resd 1
slice_rescues: resd 1
running: resd 1
wait_state: resb 1
wait_fault: resb 1
wait_ip: resw 1
scratch_end:

section .arena nobits alloc write align=4096
other_pt: resb 4096
other_stack: resb 4096

section .snapshot nobits alloc write align=4096
copy: resb 4096

section .gates progbits alloc noexec align=4096
%macro gate 2
    dw %1 - _start, 8
    db %2, 0x8e
    dw 0x8000
    dd 0xffffffff, 0
%endmacro
%assign vector 0
%rep 256
%if vector == 0xe2
    gate on_slice, 3
%elif vector == 0xe0
    gate on_tick, 3
%elif vector == 0xd0
    gate on_watch, 3
%elif vector == 14
    gate on_page, 1
%elif vector == 8
    gate fatal, 2
%elif vector == 255
    gate spurious, 0
%else
    gate fatal, 0
%endif
%assign vector vector+1
%endrep
