<p align="center"><img src="LABORATORIO/QEMU/Doc/Assets/bmo-avatar.png" width="210" alt="BMO"></p>

# BMO-X2_R | Bare Metal Orquestador

**OSOO: Sistema Operativo Orientado a Orquestación (Operating System Oriented to Orchestration).**

Proyecto independiente x86-64 de Eddi Andreé Salazar Matos, con AMD Ryzen 5 5600X como plataforma física de referencia. Su objetivo es construir un sistema que no se limite a ejecutar aplicaciones: debe coordinar CPU, memoria, dispositivos, GPU, red y servicios mediante contratos explícitos, propiedad de recursos y evidencia reproducible.

**Estado:** prototipo de ingeniería con candidatos HOST/QEMU y 14 sondas METAL independientes admitidas. El sistema integrado todavía no es una versión instalable estable, ni se ha demostrado superioridad general frente a otros sistemas. OSOO es el nombre del enfoque arquitectónico del proyecto, no una afirmación de exclusividad mundial.

[Arquitectura](#arquitectura-y-razones) · [Madurez](#madurez-verificada) · [Hoja de ruta](#hoja-de-ruta-40-objetivos) · [Evidencias](#entradas-y-evidencias) · [Reproducir](#verificar-desde-la-raíz)

## Arquitectura y razones

| Capa | Responsabilidad | Por qué |
| --- | --- | --- |
| **Ring 0 / CORE** | Admisión, memoria, identidad CPU, IRQ, DMA, WAIT e INVOKE | Mantener pequeña y auditable la frontera privilegiada. No incluir políticas de aplicaciones, HTTP ni renderizado. |
| **MASTER** | Coordinar tareas, colas y créditos entre trabajadores | Repartir trabajo según dependencia, disponibilidad y plazos; no dedicar núcleos a tareas sin beneficio medido. |
| **Guardianes** | Comprobar contratos, propiedad, límites, cancelación y retirada | Un error de un servicio no debe convertirse en autoridad sobre otro dominio. Las propiedades se prueban con casos negativos. |
| **Ring 3 / servicios** | Drivers de alto nivel, IPC, almacenamiento, interfaz, audio y aplicaciones | Separar estados y responsabilidades; madurar una pieza sin ampliar el CORE. |
| **REDZ + Rust** | Política de red declarativa y acotada, parser, permisos/visitas y transporte | Denegar por defecto; Rust ayuda con seguridad de memoria, REDZ delimita comunicaciones, los guardianes conservan autoridad. |
| **Grafito-BMO** | Escritorio, ventanas, cursor, presentación y coordinación gráfica | Una interfaz de escritorio propia que pueda evolucionar sin ampliar Ring 0. |
| **VERRANO / BSF** | API gráfica, formato de shaders y backend de GPU previstos | Expresar colaboración CPU/GPU por contratos en lugar de acoplar cada aplicación a un dispositivo. |
| **PROTON-X / CASA** | Cargador de PE y compatibilidad Win64 prevista | Ampliar compatibilidad por perfiles de API probados, sin trasladar privilegios externos. |
| **SUPER GRAFO** | Auditoría externa de fuentes, dependencias, evidencias y migraciones | Detectar cruces, evitar duplicados, conservar historial y verificar cambios. No es un servicio privilegiado del OS. |

[Reglas del orquestador](LABORATORIO/QEMU/Doc/REGLAS.md) · [Ring 0](LABORATORIO/QEMU/Doc/Rule-RING0.md) · [Ring 3](LABORATORIO/QEMU/Doc/Rule-RING3.md) · [Guardianes](LABORATORIO/QEMU/Doc/GUARDIANES.md) · [ABI](LABORATORIO/QEMU/Doc/ABI.md) · [MASTER y GPU](LABORATORIO/QEMU/Doc/CPU/CPU-GPU.md)

**Método Ring 0 vigente:** [QEMU primero, METAL por candidato](LABORATORIO/QEMU/Doc/Mantenimiento/RING0-QEMU-PRIMERO.md). Campaña del 28 de diciembre: 8/8 carriles con bancos QEMU aprobados en perfiles separados, 203 casos y dos capturas; los seis bloqueos físicos conservan su estado.

### Leyes heredadas del BMO-X original

[Ley de Ingeniería Maestra — Eddi Andreé Salazar Matos](LEY-DE-INGENIERIA-MAESTRA.md): metodología de ingeniería, dirección de IA, casos, pruebas y referencias históricas.

El [libro de reglas OSOO](LABORATORIO/QEMU/Doc/Arquitectura/OSOO-REGLAS-HEREDADAS.md) reúne FUERO, los 20 maestros, carriles L6g/L6h, coste de fallo, riesgos, consumo y los cinco ejes de medición. Su [inventario](LABORATORIO/QEMU/Reports/Mantenimiento/herencia-bmo-x-20261228.json) fija 190 documentos históricos con hashes. El [catálogo de carriles](LABORATORIO/QEMU/SQGrafo/carriles-ring0.json) clasifica 158/158 fuentes del árbol kernel sin modificar sus bytes; el guardián documental se ejecuta con `.\BMO.ps1 gestion --carriles`.

SUPER GRAFO detectó cero ciclos de dependencias en los grafos auditados del original y de Remastered; no equivale a ausencia de deadlocks ni a conocer los ciclos de CPU. Las medidas físicas nuevas por camino siguen pendientes. Un carril rojo de código puede tener evidencia verde QEMU: no se confunden riesgo, alcance de prueba y estado de congelación.

## Entradas y evidencias

| Carril | Estado | Entrada |
| --- | --- | --- |
| **OFICIAL** | 14 sondas METAL con alcance individual | [Catálogo de sondas, revisiones e informes](OFICIAL/METAL.md) / [Reglas de admisión](OFICIAL/README.md) |
| **LABORATORIO/QEMU** | Taller editable: Ring 0, Ring 3, REDZ, HOST y Grafito | [README técnico completo](LABORATORIO/QEMU/README.md) / [biblioteca](LABORATORIO/QEMU/Doc/README.md) |
| **CANDIDATOS** | Fuentes exactas de unified y perfiles independientes | [Clausura integrada](LABORATORIO/QEMU/CANDIDATOS/UNIFIED.md) / [otros candidatos](LABORATORIO/QEMU/CANDIDATOS/README.md) |
| **Preparación METAL** | Carriles Ring 0, Ring 3 y REDZ, sin promoción automática | [Plan de admisión](LABORATORIO/QEMU/CANDIDATOS/METAL/README.md) |
| **ARRANQUE PRINCIPAL** | Pendiente de integración física | [Puerta de admisión](OFICIAL/ARRANQUE_PRINCIPAL.md) |
| **Evidencias** | Informes, fotografías, capturas y recibos separados por perfil | [Catálogo de evidencias](LABORATORIO/QEMU/Reports/README.md) |
| **GESTIÓN** | Jerarquía de SUPER GRAFO y Explorer, inventario y cruces | [Gestión de carpetas](LABORATORIO/GESTION/README.md) |

La estructura física separa OFICIAL y LABORATORIO. No existen kernel/ ni ring3/ en la raíz. OFICIAL conserva revisiones exactas comprobadas; no mezcla sondas históricas con fuentes nuevas. La [referencia técnica en castellano](LABORATORIO/QEMU/REFERENCE.es.md) conserva el detalle original.

## Madurez verificada

**Corte de evidencia: 28 de diciembre de 2026, revisión `8257905`.** 🟢 significa prueba satisfactoria **solo en el perfil indicado**; 🟡 parcial o banco separado; 🔴 pendiente. HOST comprueba lógica/compilación, QEMU un invitado con hardware virtual, METAL el hardware físico. Una prueba en cualquier nivel no equivale a integración completa.

| Componente | Estado y motivo verificable | Evidencia o carpeta |
| --- | --- | --- |
| Arranque UEFI/Limine | 🟢 METAL, sondas independientes con revisiones fijadas | [14 sondas](OFICIAL/METAL.md) |
| CORE NASM, memoria y guardianes | 🟢 QEMU, 73 casos registrados de unified; RX 8.164/8.192 B, quedan 28 B | [Cierre](LABORATORIO/QEMU/Reports/closure.json) / [unified](LABORATORIO/QEMU/Reports/unified.json) |
| WAIT/INVOKE, IPC | 🟢 QEMU, canales y servicios por perfil; 🟡 servicios completos aún separados | [IPC](LABORATORIO/QEMU/Doc/Ring3/IPC.md) / [contrato ABI](LABORATORIO/QEMU/Doc/ABI.md) |
| MASTER / CPU | 🟡 METAL parcial: sondas de CPU; QEMU: coordinación y tareas aisladas. Falta integrar los doce hilos y medir carga real | [MASTER Rust](LABORATORIO/QEMU/Doc/Ring3/MASTER-RUST.md) / [MASTER](LABORATORIO/QEMU/Reports/amd-master.json) / [parked](LABORATORIO/QEMU/Reports/parked.json) |
| PCI / AMD-Vi / DTE | 🟡 METAL: reserva independiente de 2 MiB y denegación de 65.536 DTE, sin programar DMA | [SONDA19](LABORATORIO/QEMU/Doc/Metal/SONDA-19.md) / [SONDA20 pendiente](LABORATORIO/QEMU/Doc/Metal/SONDA-20.md) |
| DMA / IRQ físicas | 🔴 No demostrado en el mismo ELF físico integrado; no equivale a pruebas AMD-Vi virtuales | [Seis bloqueos del cierre](LABORATORIO/QEMU/Doc/Arquitectura/CIERRE-V1.md) |
| Entrada USB | 🟢 QEMU en unified; 🔴 hardware integrado pendiente | [Fuentes Ring 3 del candidato](LABORATORIO/QEMU/CANDIDATOS/RING3.md) / [unified](LABORATORIO/QEMU/Reports/unified.json) |
| HOST | 🟢 Verificación de manifiestos y artefactos; 🟡 SDK de aplicaciones por madurar | [HOST](LABORATORIO/QEMU/Doc/Ring3/HOST.md) |
| Grafito-BMO | 🟡 QEMU, shell, ventanas e iconos por perfiles; reconstrucción HOST posterior confirma tres ELF históricos idénticos | [Captura](LABORATORIO/QEMU/Reports/grafito-bmo-desktop.png) / [shell](LABORATORIO/QEMU/Reports/grafito-bmo-shell.json) / [ventanas](LABORATORIO/QEMU/Reports/grafito-windows.json) / [reconstrucción](LABORATORIO/QEMU/Reports/Mantenimiento/grafito-cabina-rebind-20261228.json) |
| Terminal | 🟢 QEMU, captura y comandos REDZ; sin NIC ni IPC real de red | [Terminal](LABORATORIO/QEMU/ring3/desktop/apps/terminal/README.md) / [prueba vigente](LABORATORIO/QEMU/Reports/Mantenimiento/terminal-cabina-migrated-20261228.json) |
| Cabina | 🟢 QEMU, panel e historial; 32 mensajes y prueba de pestañas con 34 mensajes, no inventario físico del escritorio | [Panel](LABORATORIO/QEMU/Reports/Mantenimiento/cabina-migrated-20261228.json) / [pestañas](LABORATORIO/QEMU/Reports/Mantenimiento/cabina-tabs-migrated-20261228.json) |
| REDZ 0.5.1 | 🟢 HOST/QEMU en política, capas, control y navegación temporal; reloj y endpoints sintéticos en invitados | [Lenguaje](LABORATORIO/QEMU/REDZ/README.md) / [versiones](LABORATORIO/QEMU/REDZ/CHANGELOG.md) / [capas](LABORATORIO/QEMU/Reports/redz-layers-guest.json) / [visitas](LABORATORIO/QEMU/Reports/redz-navigation-guest.json) |
| TCP / HTTP | 🟡 Bancos Rust HOST/QEMU; HTTP/1.1 y framing parcial 2/3, no implementaciones completas de todos los protocolos | [RED MAESTRO](LABORATORIO/QEMU/Doc/Ring3/RED-MAESTRO.md) / [TCP](LABORATORIO/QEMU/Reports/red-tcp-guest.json) / [HTTP](LABORATORIO/QEMU/Reports/red-guest.json) |
| VirtIO-net | 🟢 Q35 virtual: tráfico aislado y retirada comprobada en su perfil; 🔴 NIC física no integrada | [Prueba viva](LABORATORIO/QEMU/Reports/red-virtio-live.json) / [límites](LABORATORIO/QEMU/ring3/network/virtio/LIVE.md) |
| HTTPS | 🟡 Cuatro arranques QEMU vigentes, dos TLS 1.3/HTTP 200 y dos denegaciones con cero bytes por túnel; loopback **sin Internet externo** | [Prueba actual](LABORATORIO/QEMU/Reports/Mantenimiento/https-cargo-resolved-20261228.json) |
| Brave / navegador | 🟡 Brave HOST mediante relay fijo a YouTube, evidencia histórica de otro ELF; no navegador, DNS nativo o reproducción de video en BMO | [Recibo histórico](LABORATORIO/QEMU/Reports/red-youtube-tunnel.json) / [captura](LABORATORIO/QEMU/Reports/red-youtube-home.png) |
| Audio | 🟡 Bancos QEMU de AC97 y delegación; integración física pendiente | [Audio](LABORATORIO/QEMU/Doc/Ring3/AUDIO.md) / [delegación](LABORATORIO/QEMU/Reports/amd-audio-delegate-ring3.json) |
| DOOM/Freedoom | 🟢 QEMU, código de usuario y cuadros verificados en perfil separado; sin aceleración GPU física | [Primer juego](LABORATORIO/QEMU/Doc/Ring3/PRIMER-JUEGO.md) |
| PROTON-X / CASA | 🔴 Diseño en Remastered; la experiencia de BMO-X anterior no acredita ejecución Win64 general en este candidato | [Diseño y etapas](LABORATORIO/QEMU/Doc/Ring3/PROTON-X-CASA.md) |
| VERRANO / BSF | 🔴 Diseño; GPU AMD prevista, backend físico aún por construir | [VERRANO](LABORATORIO/QEMU/Doc/Ring3/VERRANO.md) |
| SUPER GRAFO | 🟢 Auditoría externa, 223 módulos de herramientas sin ciclos; Terminal y Cabina migrados con comprobaciones | [Gobierno](LABORATORIO/QEMU/SQGrafo/README.md) / [Cabina](LABORATORIO/QEMU/Reports/Mantenimiento/physical-cabina-migration-20261228.json) / [Terminal](LABORATORIO/QEMU/Reports/Mantenimiento/physical-desktop-migration-20261228.json) |

[Verificación de componentes del escritorio](LABORATORIO/QEMU/Doc/Mantenimiento/CARRIL-ESCRITORIO.md) · [Criterios de cierre físico](LABORATORIO/QEMU/Doc/Arquitectura/CIERRE-V1.md).

### Composición del proyecto (no porcentaje de finalización)

Inventario reproducido con SUPER GRAFO y Git en `8257905`: 1.214 de 1.231 archivos versionados indexados (98,62%; los restantes son exclusiones del índice, no pérdidas). Las líneas incluyen fuentes y pruebas en los tres árboles indicados; excluyen build, dependencias externas y los restantes árboles.

| Árbol | Archivos versionados | Archivos fuente | Líneas físicas | % de estas líneas |
| --- | ---: | ---: | ---: | ---: |
| kernel (Ring 0) | 230 | 158 | 18.151 | 43,21% |
| ring3 | 178 | 147 | 17.161 | 40,85% |
| REDZ (también Ring 3) | 73 | 36 | 6.696 | 15,94% |
| **Total** | **481** | **341** | **42.008** | **100%** |

Ring 3 + REDZ = 56,79% de líneas de estos árboles; no mide recursos de CPU, código enlazado, avance hacia 1.0 ni cobertura funcional. El ELF unified solo incorpora 25 fuentes Ring 0 y 9 Ring 3: [candado exacto](LABORATORIO/QEMU/sources.lock.json). Los 14 perfiles METAL admitidos tampoco equivalen a una sola imagen. [Auditor reproducible](LABORATORIO/GESTION/estado_metal.py).

## Hoja de ruta: 40 objetivos

Los estados no se suman en un porcentaje arbitrario. Cada objetivo necesita el alcance indicado, prueba positiva y negativa cuando corresponda, y un recibo verificable. Revisar los bloqueos antes de promover candidatos.

### A. OSOO base: soberanía del hardware (Ring 0)

1. [ ] Validar físicamente SONDA20 con el recibo del mismo ELF.
2. [ ] Cerrar identidad y admisión de los 12 hilos del Ryzen en la imagen integrada.
3. [ ] Acreditar propiedad de grupos PCI y aislamiento efectivo.
4. [ ] Acreditar RID/DTE/IRT para el dominio autorizado, denegar los restantes.
5. [ ] Demostrar una transferencia DMA acotada y rechazar acceso externo al dominio.
6. [ ] Demostrar drenaje, retirada de permisos e invalidación antes de reutilizar.
7. [ ] Confirmar IRQ física, acuse, máscara y retorno a WAIT.
8. [ ] Repetir arranque frío y casos integrados en el mismo ELF.

**Criterio de salida:** seis bloqueos de [closure.json](LABORATORIO/QEMU/Reports/closure.json) retirados por evidencia, no editando etiquetas. El [plan METAL Ring 0](LABORATORIO/QEMU/CANDIDATOS/METAL/RING0.md) conserva la frontera y presupuesto.

### B. OSOO orquestador: MASTER y guardianes

9. [ ] Repartir trabajo por dependencias y disponibilidad real.
10. [ ] Presupuesto por tarea: CPU, RAM, tiempo y E/S.
11. [ ] Control de presión y contrapresión entre colas.
12. [ ] Cancelación y recuperación de tareas fallidas.
13. [ ] Reparto dinámico y acotado sin sobrecargar un hilo innecesariamente.
14. [ ] Prioridad interactiva frente a trabajo pesado.
15. [ ] Telemetría reproducible de latencia, rendimiento y recursos.
16. [ ] Aislamiento/revocación entre servicios integrados.

**Criterio de salida:** comparar carga, latencia p50/p95/p99, recuperación y coste en METAL contra una base medida, sin confundir actividad de CPU virtual con rendimiento físico. [MASTER y rendimiento](LABORATORIO/QEMU/Doc/CPU/MASTER-RENDIMIENTO.md).

### C. OSOO conectado: Ring 3 y REDZ

17. [ ] Identidad IPC auténtica y reloj monotónico confiable.
18. [ ] Integrar política REDZ, transporte y servicio receptor; no solo bancos separados.
19. [ ] Driver de la NIC física identificada y dominio autorizado.
20. [ ] Ethernet/IP, DNS y configuración de red.
21. [ ] TCP/UDP y ciclo completo de conexiones.
22. [ ] TLS y validación de certificados; no delegar identidad a texto remoto.
23. [ ] HTTP/2 y HTTP/3 completos, incluyendo negociación y límites.
24. [ ] Permisos temporales de visita, caducidad y revocación efectiva.
25. [ ] Navegador nativo o mediante ABI compatible, integrado con REDZ.
26. [ ] Desconexión, recuperación y casos negativos de salida no autorizada.

**Criterio de salida:** tráfico controlado que atraviese el servicio real, no bypass; pruebas positivas y negativas, revocación y recuperación, evidencia del mismo perfil. [Plan REDZ](LABORATORIO/QEMU/CANDIDATOS/METAL/REDZ.md).

### D. OSOO de uso diario y gráfico

27. [ ] Sistema de archivos persistente y recuperación.
28. [ ] Administración de aplicaciones y paquetes.
29. [ ] Actualización transaccional y rollback.
30. [ ] USB, teclado, ratón y almacenamiento externo funcionales.
31. [ ] Grafito-BMO integrado, ventanas y notificaciones.
32. [ ] Audio, volumen y dispositivos.
33. [ ] Configuración gráfica, resolución y monitores.
34. [ ] Gestión de archivos y portapapeles.
35. [ ] PROTON-X/CASA con compatibilidad por perfil de API.
36. [ ] VERRANO/BSF y aceleración GPU física.
37. [ ] Juegos y ensayos de FPS, frametime, input lag y consumo en METAL.
38. [ ] Estabilidad prolongada, carga concurrente y recuperación ante fallos.
39. [ ] Imagen instalable reproducible con recuperación.
40. [ ] Documentación final y congelación de la primera versión estable.

**Criterio de salida:** entorno integrado utilizable, instalación recuperable, regresiones verificadas y [admisión OFICIAL](OFICIAL/ARRANQUE_PRINCIPAL.md). No equivale a garantizar compatibilidad con todo hardware o toda aplicación.

### Prioridad inmediata

El orden es A → B → C → D, sin impedir investigaciones separadas en LABORATORIO. SONDA20 y la frontera PCI/DMA/IRQ son el siguiente cuello de botella físico; IPC y reloj de REDZ son el siguiente cuello de botella de servicio. No instalar una variante QEMU como producto, no ampliar la puerta para acelerar una aplicación, y no cambiar un registro histórico para obtener una marca verde.

## Gestión de carpetas

```text
BMO-X2 Remastered/
├── OFICIAL/                       # Sólo METAL acreditado
├── LABORATORIO/
│   ├── GESTION/                   # SUPER GRAFO, auditoría y Explorer
│   └── QEMU/
│       ├── kernel/                # Ring 0, CORE, MASTER, memoria y dispositivos
│       ├── ring3/                 # Servicios, drivers, red y escritorio
│       │   └── desktop/apps/      # Terminal y Cabina, fuentes reales
│       ├── REDZ/                  # Política de Ring 3, ruta física conservada
│       ├── CANDIDATOS/METAL/      # Plan de admisión por responsabilidades
│       ├── tools/                 # HOST, compilación y bancos
│       ├── Doc/                   # Contratos y documentación
│       ├── Reports/               # Evidencias y recibos, no código duplicado
│       └── SQGrafo/               # Auditoría externa
├── BMO.ps1
└── README.md
```

[LABORATORIO/GESTION](LABORATORIO/GESTION/README.md) contiene la jerarquía de SUPER GRAFO. Ejecutar `.\BMO.ps1 gestion` para ver grupos y cruces, o `.\BMO.ps1 gestion --personalizar` para cargar el perfil local. Para Explorer, ejecutar `.\BMO.ps1 gestion --explorer` y abrir el acceso local BMO - EXPLORER. REDZ aparece bajo Ring 3 / Red, aun cuando su ruta física se conserva para proteger compilación y evidencias selladas.

Las migraciones físicas se ensayan primero en una copia; corregir referencias, reconstruir, verificar y registrar un commit local. Un enlace de Explorer no es una migración de fuentes. La información de SUPER GRAFO no sustituye la prueba del binario.

## Verificar desde la raíz

| Comando | Alcance |
| --- | --- |
| `python -B -m OFICIAL.verify --export` | Coteja las fuentes METAL históricas, sus informes y la exportación. |
| `.\BMO.ps1 dependencies` | Verifica el mapa de herramientas y dependencias del laboratorio. |
| `.\BMO.ps1 closure` | Reconstruye el cierre QEMU registrado y muestra bloqueos METAL. |
| `python -B LABORATORIO/GESTION/estado_metal.py` | Calcula composición, índice SUPER GRAFO y clausura del candidato. |
| `cd LABORATORIO/QEMU` | Desde ahí, `python -B -m tools red_youtube_review` coteja recibos HTTPS actuales e históricos. |
| `cd LABORATORIO/QEMU` | Desde ahí, `.\Sistema\Iniciar.ps1` es el menú del laboratorio. |

Ninguno de los verificadores instala un sistema en A:. La licencia original [Apache 2.0](LICENSE) y [NOTICE](NOTICE) permanecen en la raíz.
