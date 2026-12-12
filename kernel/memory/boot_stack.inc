; Reservas tempranas del BSP. Una pagina propia por pila.
global emergency_stack_top

section .bss nobits alloc write align=4096
stack_bottom:
    resb 4096
stack_top:
emergency_stack_bottom:
    resb 4096
emergency_stack_top:
