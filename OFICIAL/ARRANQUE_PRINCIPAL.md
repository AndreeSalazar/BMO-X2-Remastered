# ARRANQUE PRINCIPAL

**Estado:** pendiente METAL integrado. No instalar. OFICIAL contiene
fuentes probadas individualmente, no un ELF de producto.

El nombre de entrada se toma de [arranque_principal.conf](../LABORATORIO/QEMU/kernel/boot/arranque_principal.conf).
La [entrada del escritorio](../LABORATORIO/QEMU/Sistema/README.md) y el candidato
[unified](../LABORATORIO/QEMU/CANDIDATOS/UNIFIED.md) pertenecen a LABORATORIO:
su evidencia es QEMU, no un mismo arranque fisico con Grafito, REDZ y
servicios.

## Puerta de admision

- Elegir un unico ELF y las fuentes Ring 0/Ring 3 con hash bloqueado.
- Cotejar hardware, limites de CORE y ABI; observar las doce CPU activas,
  control exclusivo PCI, cobertura RID/DTE, DMA y drenaje, IRQ y casos
  integrados en la misma imagen.
- Obtener foto original, huellas del medio y resultados de arranque frio.
- Registrar pruebas por funcionalidad y fuente; ninguna sonda separada
  puede sustituir este contrato.
- Promover solo el alcance demostrado; conservar candidato, prueba
  negativa, rollback y revision anterior.

El [cierre v1](../LABORATORIO/QEMU/Doc/Arquitectura/CIERRE-V1.md) mantiene seis bloqueos
METAL. No instalar el ELF de LABORATORIO automaticamente ni borrar las
fuentes necesarias para reconstruir los perfiles.
