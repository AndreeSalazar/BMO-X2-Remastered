# REDZ: carril de red en Ring 3

- [Lenguaje](../../REDZ/README.md), [transporte](../../ring3/network/README.md), [RED MAESTRO](../../Doc/Ring3/RED-MAESTRO.md).
- REDZ tiene 73 archivos Git; el ensayo SUPER GRAFO de traslado a ring3/network/redz
  reconecto 53 referencias en 33 archivos, pero encontro 25 referencias selladas,
  69 referencias textuales pendientes, 9 formatos movidos sin interprete, 1 cruce no resuelto.
  El verificador rechazo la copia. Se conserva la ruta fisica actual; la jerarquia Explorer
  agrupa REDZ bajo Ring 3 / Red, sin duplicar fuentes.
- [Prueba actual](../../Reports/Mantenimiento/https-cargo-resolved-20261228.json):
  cuatro arranques QEMU de TLS local, dos 200 OK y dos denegaciones de cero bytes;
  ELF reproducible por modo, BME apagado y DMA retirado al final de la prueba Q35.
- [Prueba externa historica](../../Reports/red-youtube-tunnel.json) corresponde a otro ELF:
  Brave HOST por relay fijo, no navegador o DNS nativo, no prueba METAL.
- La compilacion del tunel selecciona artefactos emitidos por Cargo, no restos .rlib de builds anteriores.

## Orden de integracion

1. Conservar la frontera de Ring 0 y demostrar grupo PCI/DMA/IRQ fisicos.
2. Unir control REDZ y transporte a un servicio receptor IPC con identidad y reloj confiables.
3. Probar caducidad de visita, retorno a deny por defecto, revocacion y trazabilidad.
4. Integrar NIC fisica identificada con permisos minimos; VirtIO Q35 no es el driver fisico.
5. Probar DNS, TLS y origen exacto en red cerrada; solo despues habilitar salida controlada.
6. Ejecutar navegador nativo por compatibilidad ABI y UI cuando exista un perfil integrado.

No se instala A: ni se amplia el CORE por este documento.
