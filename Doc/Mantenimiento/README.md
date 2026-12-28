# Gestion de carpetas y mantenimiento de BMO

La estructura sigue las responsabilidades, no el tipo de archivo por separado.

| Carpeta | Dueno y proposito | Politica |
| --- | --- | --- |
| OFICIAL | Fuentes historicas con evidencia METAL; Arranque Principal pendiente | No declarar integracion sin arranque fisico |
| LABORATORIO/QEMU | Candidato integrado en QEMU | No promover a OFICIAL automaticamente |
| kernel | Ring 0 NASM, perfiles, reglas e imagen | Protegida: mantener rutas, includes y huellas |
| ring3 | Servicios, drivers, UI y clientes | Protegida: cambios por carril y pruebas |
| REDZ | Lenguaje, reglas y perfiles de red | Congelada; sin mezclar con HOST |
| tools | Construccion, verificacion y bancos HOST | Conservar comandos y mapa de dependencias |
| SQGrafo | Sincronizacion, continuidad y auditoria | Codigo separado de tests |
| SQGrafo/tests | Casos unitarios de continuidad | Descubrimiento recursivo estable |
| Doc/Arquitectura | Contratos, decisiones y cierre de versiones | No mover rutas de reglas sin verificar |
| Doc/Metal | Sondas fisicas y candidatos | No confundir con QEMU |
| Doc/Mantenimiento | Inventario, retencion y organizacion | Documentos de gestion, no contratos de ABI |
| Reports | Evidencia operativa con rutas estables | No mover informes referenciados por bancos |
| Reports/Mantenimiento | Recibos de limpieza y gobierno | Versionar resumen; detalle grande en build |
| build | Salidas temporales, caches y respaldos | Nunca versionar; proteger backups/rollback |
| Sistema y Actualizaciones | Entrada del propietario y estado de entregas | No sustituir scripts ni imagen sin permiso |

## Migracion controlada del 28 de diciembre

- [Maduracion](MADURACION.md) y [auditoria](AUDITORIA-CARPETAS.md).
- Tres recibos de mantenimiento en [Reports/Mantenimiento](../../Reports/Mantenimiento/).
- Cinco pruebas en [SQGrafo/tests](../../SQGrafo/tests/). El comando
  `python -B -m unittest discover -s SQGrafo` sigue funcionando.
- [Catalogo completo](../../Reports/README.md), que conserva las rutas nuevas.

SUPER GRAFO no detecto consumidores de compilacion para los diez archivos.
Git y los enlaces Markdown se revisaron aparte. Los registros historicos,
por ejemplo Reports/resources.json, conservan las rutas de su revision
original; no reescribir evidencia historica para simular un nuevo ensayo.

## Antes de mover otro archivo

1. Examinar referencias Git, SUPER GRAFO, manifiestos, includes y comandos.
2. Si es una ruta de arranque, ABI, evidencia activa o dato externo,
   mantenerla y registrar el motivo hasta tener un plan de migracion.
3. Mover por familia con Git, comprobar SHA-256 del contenido, ajustar
   enlaces relativos y comprobar dependencias.
4. Ejecutar las pruebas pertinentes y comprobar que no haya enlaces rotos.
5. Resincronizar SQGrafo; no promover pruebas HOST/QEMU a METAL.

Auditar la jerarquia por niveles: `python -B -m SQGrafo.audit_tree --depth 2 --layout --graph`.
El control de layout detecta tests y recibos fuera de su carril, faltantes
de gestion y salidas build versionadas. No mueve ni elimina automaticamente.

## Reinicio profundo de build, sin perder fuentes

- `tools/maintenance/reset-build.ps1`: simula el retiro de resultados de
  compilacion de bancos viejos y caches Cargo comprobadas. `-Apply` activa
  el retiro. Conserva el banco mas nuevo de cada familia, las referencias
  Git, las ultimas 12 horas y las carpetas desconocidas o protegidas.
- `tools/maintenance/dedupe-firmware.ps1`: simula copias antiguas de
  code.fd y BOOTX64.EFI con SHA-256 identico a QEMU/Limine originales.
  Conservar originales, vars.fd, capturas, respaldos y sondas.
- No borrar build entero. Limine, archivos fuente de DoomGeneric,
  toolchains descargados, Python offline, instaladores y rollback no son
  caches de compilacion. Los datos locales restantes no se eliminan por
  extension desconocida.
- Cargo HOST de audio: build/cache/cargo-audio-host. Cargo audio CPL3:
  build/cache/cargo-doom-audio-guest. Caches separadas, incremental
  desactivado, objetos de invitado exclusivos de cada banco.
  Los ejecutables de pruebas de audio HOST se generan y se retiran en
  un directorio temporal de alcance controlado.
- [Recibo del reset y reconstruccion](../../Reports/Mantenimiento/maintenance-deep-clean-20261228.json).
  Dos compilaciones Doom C/Rust (95 unidades) produjeron el mismo SHA-256.
  Se cotejo el contrato integrado NASM/Rust con los 73 casos QEMU
  registrados; no se abrio QEMU ni se hizo un ensayo METAL nuevo.

La reconstruccion tambien detecto una huella documental anterior, del
contrato CIERRE-V1, que quedo desactualizada al registrar SONDA19 sin
promover DMA. El [recibo documental](../../Reports/Mantenimiento/maintenance-closure-doc-20261228.json)
declara esa unica revision por separado. Reports/closure.json y la
historia del avance 0.1 se conservan byte por byte. No se marca METAL ni
se eliminan bloqueos.
