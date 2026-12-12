# CPU

Dueno del estado de descriptor y control del BSP. La entrada de
`early_tables.inc` exige IF=0 y RSP en el extremo superior de la pila BSP.
Ejecuta `lgdt`, `lidt` y `ltr`, usa AX para la TSS y transfiere
control al selector de sonda por salto directo. La GDT conserva descriptores
equivalentes para los selectores 0x28 y 0x30 de la entrega Limine. La
IDT temprana habilita #UD (6), #DF (8), #GP (13), #PF (14), IRQ0 (32) e IRQ10 (42), todos con DPL0
y selector 0x08. #PF usa IST1 y #DF usa IST2. La TSS tiene I/O bitmap fuera del
limite y RSP0 a 1536 bytes por debajo del extremo superior de la pila BSP.
Los marcos de #UD y #GP desde CPL3 quedan separados de A, B e IST3.
En CPL0 esas dos excepciones conservan la pila en uso.

QEMU observa GDTR, IDTR, TR, el campo busy de la TSS y CS 0x08.
IRQ0 o IRQ10, segun el perfil, entra por IST3. La sonda comprueba SYSCALL, FXSR, SSE y SSE2
mediante CPUID. Con EM, TS u OSXSAVE activos se detiene. Se habilita
OSFXSR. Cada tarea recibe una imagen inicial con FCW 0x37f, MXCSR 0x1f80
y registros limpios. Las areas de 512 bytes comienzan en los offsets
1296 y 1808 de la pagina supervisora de datos. FXSAVE64 y FXRSTOR64
operan en los cambios de tarea. El kernel evita usar SIMD en el resto
de las rutas. QEMU coteja XMM0 inicial cero y los testigos -3 y -2
tras el relevo. No se acredita todo el estado extendido ni AVX.
[FXSAVE](https://www.felixcloutier.com/x86/fxsave) y
[FXRSTOR](https://www.felixcloutier.com/x86/fxrstor).
