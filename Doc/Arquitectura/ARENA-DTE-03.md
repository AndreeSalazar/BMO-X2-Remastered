# Arena DTE de la fase 0.3: contrato de reserva

Estado HOST, laboratorio sintetico, sin direcciones fisicas reales. No se
escribe AMD-Vi, PCI, EFI, memoria fisica ni el manifiesto del kernel.
El ELF unified y usb16 no cambian. Los dos bloqueos de 0.3 se conservan.

## Coste y origen

[AMD IOMMU 48882, rev. 3.09](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf),
seccion 2.2.2 y tablas 8, 9, 13. Una entrada ocupa 32 B. Con todos los
indices de 16 bits, la arena son 65536 entradas / 512 paginas / 2 MiB,
independientemente de seleccionar 1, 2, 4 u 8 segmentos completos.
La cobertura de los 42 RID observados no equivale a cubrir el alcance
IVRS de 65531 RID. El coste adicional frente a 144 KiB es 1904 KiB.

El modelo genera exactamente los bytes de denegacion ya revisados por
phase03: V=1 y TV=0, sin traducciones concedidas. V=0 no es denegacion.
IV=0 no demuestra bloqueo de interrupciones; 0.4 exige su propio
contrato. No confundir la representacion DTE con una IOMMU habilitada.

Propuesta: arena de datos independiente, no integrar 2 MiB al ELF RX
ni a la cuota estanca de Ring 0. El propietario debe aprobar la reserva
externa y su contrato de memoria antes de cambiar el perfil fisico.
Los intervalos del banco son ficticios; no son direcciones del Ryzen.
El modelo exige disponibilidad, limite SPA, alineacion, ausencia de
solapes, indices unicos de segmento y distancia de las reservas de
kernel, firmware, MMIO y clientes. No acepta segmentos no anunciados.
El contrato usa la cobertura conservadora completa hasta justificar una
exclusion con evidencia; no publica ni escribe registros.

## Baja y reaprovechamiento

No reutilizar paginas por observar un contador en cero. El recibo del
modelo debe corresponder a la misma identidad, generacion y arranque de
la arena. Requiere concesion exclusiva acreditada, handles y mapas
retirados, BME de todos los miembros desactivado, pendientes conocidos
a cero, invalidacion completada, barrera de finalizacion y doce acuses
de CPU. No inferir exclusividad de un grupo ni aceptar un recibo ajeno.
Los 54 controles son pruebas HOST de representacion y de un oraculo
sintetico; ni uno acredita drenaje fisico.

Revisar Reports/dte-arena03.json con
python -B -m tools dte_arena03 --review.
La opcion --require-metal devuelve 2 incluso si todos los controles
de HOST pasan. Las huellas de herramientas y de candidato se registran.

## Decision del propietario y sonda 19

El 27 de diciembre, el propietario aprobo 2 MiB exclusivos fuera de CORE.
No autorizo por ello PCI, AMD-Vi, DMA ni cambiar el medio de arranque.
La [sonda 19](../Metal/SONDA-19.md) separa un modulo del cargador del
ELF diagnostico: 1158 B RX, 8192 B RW de la sonda, 2097152 B externos.
En QEMU se valida tipo 6 de Limine, ausencia de solape con el ELF,
limite SPA, alineacion y el contenido exacto de todas las entradas.
No es una reserva activa del futuro asignador de BMO ni una tabla publicada.
El CORE integrado y sus cuotas no cambian. Los dos bloqueos siguen.
En placa, el 27 de diciembre, la [foto original](../../Reports/metal-c47a325.jpg)
muestra la fase 09, base B18BD000, 512 paginas de tipo 6 y 65536 DTE
sin concesiones. La prueba sigue independiente; no fijar la base ni
publicar los registros AMD-Vi a partir de ella.
