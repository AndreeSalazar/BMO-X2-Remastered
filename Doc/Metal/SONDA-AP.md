# SONDA 02 / MASTER + AP 02

El [registro de la placa](../../Reports/metal-dd39524.json) conserva la
[foto](../../Reports/metal-dd39524.png) del arranque con acuse del AP 02.
La prueba siguiente es [SONDA 03](SONDA-IPI.md).

El [arranque BSP 01](../../Reports/metal-5d0b3ae.json) confirmo la firma, el BSP y el
inventario ACPI. La [medicion por hilo](../../Reports/amd-mp.json) ubica el
ID 2 en el nucleo 1. Aqui se comprueba su respuesta dentro de BMO-X2_R.

## Prueba en el Ryzen

Seleccionar **BMO-X2_R** y esperar a que termine el panel MASTER + AP 02.
Fotografiarlo completo y reiniciar con el boton del equipo. No necesita
teclado, no guarda registros en el disco y no reinicia por su cuenta.
Ante una parada parcial, fotografiar y reiniciar pronto. Si el directorio
MP se rechaza, pueden quedar AP en espera activa dentro de Limine.

| Fila | Objetivo en metal | Lectura |
|---|---|---|
| FASE HOJA | 00000009 8000001E | El BSP acepto la respuesta. La hoja 0B es de control virtual. |
| MP REPOSO | 00000FFF 00000FFA | IDs 0 a 11 en MP. Los bits 1 y 3 a 11 marcan llegada antes de HLT. |
| META ID | 00000002 00000002 | Destino publicado e ID local observado. |
| CORE ACK | 00000001 00000001 | Nucleo 1 y recibo correcto. |
| Final | FIN / MASTER + AP 02 OK | Ambos caminos de identidad pasaron sus controles. |

Las [fases 02 a 07](SONDA-BSP.md) conservan el significado del BSP.
En fase **08** el BSP rechaza la entrega o el recibo. MP cero indica
directorio incompleto o rechazado. META cero indica que el BSP no publico
la prueba del AP 02. Con META 2 y ACK cero vencio la espera conjunta.
REPOSO incompleto indica que faltaron bits al cierre. Con ACK FF el AP
rechazo su identidad o topologia. El BSP muestra la instantanea final
y nunca asciende un vencimiento a exito por una escritura tardia.

## Contrato

1. El [cargador](../../kernel/boot/ryzen_ap.conf) prepara los once AP
   y espera direcciones de entrada. En QEMU esa espera consume CPU.
   La sonda depende de Limine MP. No emite INIT ni SIPI propios.
2. El [MASTER](../../kernel/cpu/amd/ryzen_5_5600x/diagnostics/master_ap.inc)
   valida MADT y CPUID antes de recorrer la respuesta MP. Verifica que
   cabecera, vector y doce descriptores esten en regiones del cargador
   ya acotadas, sin alias. Confia en el mapa, los punteros iniciales y
   la estabilidad de las estructuras del cargador durante la entrega.
3. Dos sitios LOCK CMPXCHG exigen destino cero. Diez AP van a una entrada
   de 20 B sin llamadas ni uso de pila. Cada uno marca su ID de descriptor
   mediante LOCK BTS y se detiene. Solo AP 02 coteja RDI, cambia de pila
   y ejecuta CPUID. La hoja AMD exige EAX 2, EBX 101h y nodo 0.
4. En memoria WB de x86, AP 02 publica sus datos antes del recibo alineado
   de 32 bits. MASTER conserva una copia separada tras observar las dos
   condiciones. Hay hasta 1 048 576 consultas con PAUSE, sin equivalencia
   fija en milisegundos. No hay reintento ni reciclaje de la memoria.
5. Solo el BSP dibuja. IF y DF quedan a cero. No hay IDT propia, cambio
   de CR3, guarda de pila, escritura de MSR, PCI, entrega de IRQ, CPL3 ni
   permisos DMA nuevos. El estado de dispositivos heredado sigue fuera
   del alcance de la prueba.

## Coste y evidencia

| Carril | Estado y evidencia |
|---|---|
| Critico | Verde en [QEMU](../../Reports/ryzen-ap.json). Dos enlaces iguales, 15 mutaciones y 20 arranques. QMP verifica los doce HLT en el caso normal, pilas, destinos, imagen y pixeles. |
| Integracion | Verde solo para el acuse de AP 02 fotografiado y el medio cotejado. Los bits previos a HLT no miden el reposo electrico. |
| Recursos | RX critico 2547 de 4096 B. Quedan 1549 B. Estado 1416 B en una pagina y dos pilas de 4096 B. Total reservado 16 KiB con RX. Cada pila usa 8 B de retorno. |
| Dispositivos | Rojo para servicios SMP, USB B, DMA e IRQ fisicas con esta imagen. No autoriza congelar. |

El ELF ocupa 10040 B. Dos dibujos de 835584 B cada uno usan el framebuffer
prestado. Cargador, sus pilas y pantalla quedan fuera de la reserva propia.
El informe mide segundos de CPU del proceso completo de QEMU con firmware.
Faltan medidas de CPU por modulo, vatios y temperatura en placa.

Desde la raiz ejecutar `python -B -m tools survey_bench --ap` para los
arranques en ESP temporales. Las copias de control reproducen registros
AMD o inyectan fallos solo dentro del banco. El ELF normal de QEMU y de
la placa es el mismo. El control `replay` no se instala. Para comparar
los tres archivos en el volumen sin escribir usar
`python -B -m tools survey_bench --ap --review --media A:/`.

La entrada BMO-X2_R conserva el cargador en `\EFI\BMO-X2\BOOTX64.EFI`.
Para volver al BSP 01, restaurar solo entry.elf y limine.conf desde
`build/host/respaldo-bsp01-5d0b3ae/EFI/BMO-X2` en el equipo de prueba.
Comprobar con el mismo comando sin `--ap`. El respaldo es local.
