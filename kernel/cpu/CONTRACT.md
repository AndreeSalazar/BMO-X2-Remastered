# CPU

Dueno del estado de descriptor y control del BSP. La entrada de
`early_tables.inc` exige IF=0 y RSP en el extremo superior de la pila BSP.
Ejecuta `lgdt` y `lidt`, conserva los registros generales y transfiere
control al selector de sonda por salto directo. La GDT conserva descriptores
equivalentes para los selectores 0x28 y 0x30 de la entrega Limine. La
IDT temprana habilita los vectores 6 (#UD) y 13 (#GP), ambos con DPL0,
selector 0x08 y sin IST.

QEMU observa GDTR, IDTR y el selector de codigo 0x08 dentro del manejador.
La tabla temprana solo acredita estos casos controlados con IRQ enmascarables
desactivadas. TSS e IST llegan con el caso que usa su pila. CPUID y otros
vectores quedan en diseno.
