# CPU

Dueno del estado de descriptor y control del BSP. Recibe la entrega de
`entry`, instala GDT e IDT propias y mantiene IRQ desactivadas hasta que
el banco pruebe los manejadores. CPUID determina que rasgos se pueden
activar. La primera prueba observa GDTR e IDTR en QEMU y valida que sus
rutas pertenecen a la imagen. TSS e IST llegan con la prueba que usa
su pila. Estado: diseno.
