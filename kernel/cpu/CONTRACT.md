# CPU

Dueno del estado de descriptor y control del BSP. La entrada de
`early_tables.inc` exige IF=0 y RSP en el extremo superior de la pila BSP.
Ejecuta `lgdt`, `lidt` y `ltr`, usa AX para la TSS y transfiere
control al selector de sonda por salto directo. La GDT conserva descriptores
equivalentes para los selectores 0x28 y 0x30 de la entrega Limine. La
IDT temprana habilita #UD (6), #DF (8), #GP (13) y #PF (14), todos con DPL0
y selector 0x08. #PF usa IST1 y #DF usa IST2. La TSS tiene I/O bitmap fuera del
limite y RSP0 en el extremo superior de la pila BSP.

QEMU observa GDTR, IDTR, TR, el campo busy de la TSS y CS 0x08.
La tabla temprana solo acredita estos casos controlados con IRQ enmascarables
desactivadas. La sonda CPL3 comprueba SYSCALL mediante CPUID.
Los vectores de IRQ quedan pendientes.
