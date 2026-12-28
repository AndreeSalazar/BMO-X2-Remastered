# SONDA 22 - CPU + reserva externa (pasiva)

Fecha: 28 diciembre 2026. Nuevo ELF independiente basado en la reserva pasiva de SONDA 19. Consulta el número de CPU publicado por Limine sin asignar callbacks ni iniciar tareas en otros núcleos. Conserva la comprobación del módulo de 2 MiB; no programa PCI, IOMMU, DMA, IRQ ni modifica el CORE. No constituye el perfil integrado 1.0.

## Laboratorio QEMU

Cuatro arranques (dos campañas), con un mismo ELF reproducible de 9 688 bytes, 1 213 bytes RX y 8 192 bytes de datos. Con 12 CPU, fase 09; con 2 CPU, fase 06 por cantidad distinta. En ambos casos se verificaron 512 páginas, 65 536 entradas y cero permisos. La captura real muestra CPU ESPERA 0000000C/0000000C. [Informe](../../Reports/sonda22.json), [captura](../../Reports/sonda22.png), [huellas del paquete](../../Reports/sonda22-package.json).

La candidata independiente de laboratorio se conserva en `build/candidate-sonda22`, cuatro archivos cotejados byte a byte. No está instalada en A: ni integrada en el menú existente. Nombre propuesto: **SONDA 22 - CPU + reserva sin DMA**. No reemplazar el EFI, el arranque previo ni el CORE oficial. No declarar METAL antes de observar y verificar la misma imagen en el equipo físico.

Reproducción del banco de diagnóstico pasivo: `python -B -m tools.metal.sonda22` desde LABORATORIO/QEMU. QEMU sin red ni discos físicos, sin ventanas visibles. La prueba no acredita actividad AP, pertenencia PCI, aislamiento activo, drenaje ni entrega física de IRQ. Los criterios de 1.0 permanecen abiertos.