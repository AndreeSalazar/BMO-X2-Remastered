; Solo supervisor. La direccion del contexto no se acepta como argumento.
section .pair progbits alloc write align=16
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
budget: dq 0
expired: dq 0
last_fault: dq 0
saved_pt: times 6 dq 0
align 16, db 0
%macro clean 0
    dw 0x37f
    times 22 db 0
    dd 0x1f80
    times 484 db 0
%endmacro
driver_fx: clean
reader_fx: clean
align 16, db 0
idt:
%assign n 0
%macro gate 2
    dw %1-_start,8
    db %2,0x8e
    dw 0x8000
    dd 0xffffffff,0
%endmacro
%rep 48
%if n == 47
    gate ghost_slave,3
%elif n == 39
    gate ghost_master,3
%elif n == 32
    gate timer_irq,3
%elif n == 42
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
state_end:
global idt
section .payload progbits alloc noexec align=4096
incbin "driver.bin",0,4096
times 4096 db 0
; Marco 14 exclusivo AMD-Vi. Invalidar DTE y despues E/S en cada cierre y alta.
dq 0x2000000000000028,0
times 3 dq 0x3000000100000000,0x1000
times 4096-64 db 0
incbin "driver.bin",4096
times 16384-($-$$) db 0
section .reader progbits alloc noexec align=4096
incbin "reader.bin"
times 12288-($-$$) db 0
