# SONDA 22 - CPU + reserva externa (pasiva)

Fecha: 28 diciembre 2026. Nuevo ELF independiente basado en la reserva pasiva de SONDA 19. Consulta el número de CPU publicado por Limine sin asignar callbacks ni iniciar tareas en otros núcleos. Conserva la comprobación del módulo de 2 MiB; no programa PCI, IOMMU, DMA, IRQ ni modifica el CORE. No constituye el perfil integrado 1.0.

## Laboratorio QEMU

Cuatro arranques (dos campañas), con un mismo ELF reproducible de 9 688 bytes, 1 213 bytes RX y 8 192 bytes de datos. Con 12 CPU, fase 09; con 2 CPU, fase 06 por cantidad distinta. En ambos casos se verificaron 512 páginas, 65 536 entradas y cero permisos. La captura real muestra CPU ESPERA 0000000C/0000000C. [Informe](../../Reports/sonda22.json), [captura](../../Reports/sonda22.png), [huellas del paquete](../../Reports/sonda22-package.json).

La candidata independiente de laboratorio se conserva en `build/candidate-sonda22`, cuatro archivos cotejados byte a byte. No está instalada en A: ni integrada en el menú existente. Nombre propuesto: **SONDA 22 - CPU + reserva sin DMA**. No reemplazar el EFI, el arranque previo ni el CORE oficial. No declarar METAL antes de observar y verificar la misma imagen en el equipo físico.

Reproducción del banco de diagnóstico pasivo: `python -B -m tools.metal.sonda22` desde LABORATORIO/QEMU. QEMU sin red ni discos físicos, sin ventanas visibles. La prueba no acredita actividad AP, pertenencia PCI, aislamiento activo, drenaje ni entrega física de IRQ. Los criterios de 1.0 permanecen abiertos.
## Instalación y resultado físico

El 28 de diciembre se verificó la selección de la opción 14 en una copia del menú FAT32 en QEMU, fase 09. [Menú](../../Reports/sonda22-menu.png), [panel](../../Reports/sonda22-menu-result.png), [registro](../../Reports/sonda22-menu.json). Con autorización del propietario se añadieron solo dos archivos nuevos y la entrada 14; [recibo](../../Reports/sonda22-install.json). La foto de las 12:54 Lima confirma fase 09, perfil 22 (16 hex), 512 páginas tipo 6, 65 536 entradas, cero grants y CPU 0C/0C. Cotejadas las 19 huellas del medio y 17 respaldos al regresar a Windows. [Recibo visual](../../Reports/sonda22-metal-20261228.json). No se materializó el JPEG en el entorno. La prueba sigue siendo pasiva, no certifica aislamiento activo ni cierra los criterios de integración.