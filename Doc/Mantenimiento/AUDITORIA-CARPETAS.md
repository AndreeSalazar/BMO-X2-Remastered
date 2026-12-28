# Auditoria de carpetas: corte 2026-12-28

Revision inicial 41e96584545b68fcdadb54058a9a53e0b1ab2990.
Este corte organiza HOST; no cambia Ring 0, ABI, REDZ, Rust ni Grafito-BMO.

| Inventario inicial | Archivos | Bytes logicos |
| --- | ---: | ---: |
| Git versionados | 1165 | 24811860 |
| Reports | 256 | 18133421 |
| tools | 311 | 2100376 |
| kernel | 230 | 1615384 |
| ring3 | 178 | 613093 |
| REDZ | 73 | 262058 |
| build/host generado | 140263 | 29274075690 |

SUPER GRAFO: 1151 archivos indexados, 624 fuentes leidas, 1254 relaciones,
0 ciclos, 279 commits, indice y analisis no recortados. No confundir
archivos visibles/indexados con todos los archivos de Git o del volumen.
El umbral de 30 dias no devuelve candidatos; el de 7 dias da 128 archivos,
502181 bytes (2.02% del peso indexado). No son archivos inutiles:
incluye bancos Doom, Cabina, MASTER, escritorios y contratos activos.
Conservar todos los archivos versionados salvo cambio individual probado.

## Clasificacion y control

- Fuentes soberanas: kernel, ring3, REDZ.
- Bancos reproducibles: tools, SQGrafo; no mezclar ejecutables con fuentes.
- Evidencias: Reports, catalogo por familia en [Reports](../../Reports/README.md).
  Rutas estables para preservar referencias y huellas.
- Guia y decisiones: Doc, Sistema, Actualizaciones; recursos visuales en Doc/Assets.
- Generados: build, target, caches. No versionar ni confundir con instaladores.
- Reservas: build/backups, build/rollback, ZIP de sondas; excluidos del borrado.

Aplicacion delimitada: 15 binarios redundantes, 62784736 bytes logicos,
reteniendo copia con SHA-256 igual. No se borro ninguna fuente ni evidencia.
El banco host concentra el peso: Doom USB live 9.51 GB; audio-pair 1.82 GB;
Doom IWAD 1.43 GB; Doom guest 1.39 GB. Son candidatos a retencion por familia
y regeneracion, no a borrado global. Los ultimos perfiles, pruebas y
referencias cruzadas deben conservarse antes de cualquier segunda pasada.

## Alertas de seguridad (lectura inicial)

SUPER GRAFO reporto diez archivos como causas probables, no diez fallos
reproducidos. Se revisaron los sitios:

| Archivo | Observacion / siguiente comprobacion |
| --- | --- |
| ring3/audio/src/doom_ffi.rs | bmo_mix_submit es unsafe FFI; nulidad y longitud no prueban allocation valida. Documentar contrato C y comprobar vida del WAD; no abrir nuevo ABI. |
| ring3/desktop/surface/surface_abc.rs | Vistas de paginas fijas R/NX y RW/NX; verificar mapeo disjunto y vigencia en el perfil, no solo comentario. |
| ring3/network/virtio/guest/http_live.rs | NET_READY/NET_COUNTS se escriben volatile mediante puntero raw; revisar un solo productor y publicar con atomic cuando haya observador concurrente. |
| ring3/network/virtio/guest/routes_brave.rs | NET_READY misma condicion; no asumir volatile equivalente a atomic. |
| ring3/network/virtio/guest/tunnel_live.rs | NET_READY/NET_COUNTS misma condicion. No cambiar REDZ congelado sin banco especifico. |
| ring3/probes/platform.rs | Prestamo de 4096 bytes, limite de tabla comprobado; verificar hoja/vida del prestamo antes de WAIT. |
| ring3/services/audio_pair.rs | Banco fijo R/NX exclusivo al consumidor por contrato; cotejar mapa y revocacion antes de usar. |
| ring3/services/frame_bands_smp.rs | Entrada y salida fijas; cotejar paginas por AP, propiedad y no solape. |
| tools/amd/audio_delegate.asm | _start no es funcion SysV llamada; alerta r15 no prueba violacion de callee-saved. Mantener contrato de arranque Q35. |
| tools/doom/heap_probe.c | El banco verifica previamente cada retorno de malloc contra ARENA; free recibe exactamente esos punteros. La alerta lexical sola no justifica borrar ni cambiar el test. |

Nada de lo anterior promueve el estado a METAL. SONDA20 permanece pendiente
de evidencia fisica. La ruta de versiones 0.2 y 0.3 permanece en CIERRE-V1.

## Diferencia del mapa HOST

El mapa Reports/toolchain.json de la revision inicial omitia diez modulos
ya existentes (Grafito, cursor e iconos, terminal y tres bancos REDZ).
Se comparo el mapa antes de registrar: diez entradas e imports nuevos,
ninguna eliminacion ni cambio de perfiles, dependencias externas o pasos
de revision. Se regenero mediante tools dependencies --record y se cotejo
el resultado de nuevo. No se cambio el codigo de los servicios congelados.
