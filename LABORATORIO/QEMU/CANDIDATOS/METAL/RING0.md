# Ring 0: autoridad y hardware

- Fuentes [kernel](../../kernel/README.md); clausura exacta [25 fuentes](../RING0.md).
- [Cierre por hitos](../../Doc/Arquitectura/CIERRE-V1.md): seis bloqueos METAL.
- 8164/8192 bytes RX del CORE integrado, margen 28 bytes.
- Primero identidad CPU, grupo PCI, RID/DTE y aislamiento; luego DMA/drenaje, IRQ y mismo ELF.
- SONDA20 requiere recibo fisico; reserva SONDA19 no concede DMA.
- No trasladar fuentes selladas ni insertar HTTP/TLS/REDZ en Ring 0.

Ninguna fuente nueva se agrega al CORE en este cambio.
