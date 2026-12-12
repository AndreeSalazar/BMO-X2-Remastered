; Reserva BSP temprana. Una sola pila con propietario explicito.
section .bss nobits alloc write align=16
stack_bottom:
    resb 4096
stack_top:
