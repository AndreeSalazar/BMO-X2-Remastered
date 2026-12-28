# OSOO: reglas heredadas, carriles y motivos

**Corte 28 de diciembre de 2026.** BMO-X2_R hereda conocimiento de BMO-X, no sus permisos, binarios, cifras, ni sus errores. La autoridad vigente sigue en [Rule-RING0](../Rule-RING0.md), [Rule-RING3](../Rule-RING3.md), [guardianes](../GUARDIANES.md), [ABI](../ABI.md) y [semaforos](../SEMAFOROS.md). Este libro complementa su gobierno sin cambiar los contratos sellados de unified.

## 1. De donde procede la herencia

SUPER GRAFO analizo el BMO-X historico (`BMO-X-x86-64`, revision `6076bdefefc67877419ca53633c6e40cb45fc92d`) y el taller Remastered. El [inventario historico](../../Reports/Mantenimiento/herencia-bmo-x-20261228.json) registra las rutas, titulos, lineas y SHA-256 de 190 documentos: los 5 de FUERO, 20 libros maestros, 13 de identidad, 94 planes y otros 58 documentos de arquitectura, metas, evidencia y componentes. Catalogo automatico y lectura tematica no equivalen a validar todas las afirmaciones historicas.

Fuentes originales centrales: [FUERO, Meta-Kernel](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-KERNEL_HARD.md), [Meta-App](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-APP_HARD.md), [Meta-SDK](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-SDK_HARD.md), [semaforo completo](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/docs/plan/PLAN_EL_SEMAFORO_COMPLETO.md), [censo de ejes](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/docs/CENSO_DE_EJES.md). La revision local coincide con la referencia origin/main observada; la disponibilidad web no se prueba aqui.

### Las leyes que sobreviven

| Ley del padre | Regla en OSOO y motivo |
| --- | --- |
| L0 | Sin metro, dato y guardian que pueda negar, una optimizacion no esta acreditada. |
| L1 y L2 | Toda regla cuantitativa identifica componente, unidad, origen y alcance: MEDIDO, SILICIO o LITERATURA. No mezclar. |
| L3 | Escribir que empeora y que se sacrifica; ancho de banda y latencia no son la misma meta. |
| L4 | Probar el NO; una regla que nunca rechaza no ha demostrado su funcion. |
| L5 | Fijar contratos, consultar hechos del hardware. No adivinar topologia, limites, direcciones ni capacidades. |
| L6a/b/c | Cortar por responsabilidad, pregunta, estado y simetria. Umbral vigente de 1000 lineas fisicas, excepcion justificada. |
| L6d | Una migracion sin cambio funcional debe reconstruir los mismos bytes; si no, es nueva variante con evidencia independiente. |
| L6e/f/g | Declarar coste del fallo, fuentes potenciales de fallo y riesgo de tocar. Dividir por masas reales, no por color global. |
| L6h | Registrar quien inicia trabajo en reposo; llamar desde un tick no vuelve al llamado un nuevo reloj. |
| L6i/j | La negacion es inequivoca y los errores no cambian de significado entre lados de la ABI. |
| L7, L8, L8b | Propiedad, jerarquia y direccion de dependencias explicitas; una capa no inventa al principal superior. |

Las 94 hojas de planes antiguos son antecedentes, no tareas automaticamente abiertas de Remastered. Reordenar por lo que desbloquea, corrige un dato engañoso, ya tiene prueba, requiere METAL o no bloquea nada. El [README raiz](../../../../README.md) conserva los 40 objetivos vigentes.

## 2. Los anillos se dividen por autoridad, nunca por directorio

| Responsabilidad | Ring 0 estricto | Ring 3 o HOST | Motivo |
| --- | --- | --- | --- |
| Arranque y firmware | Entrada, mapas, pilas, excepciones | Construccion, verificacion y paquetes en HOST | Privilegio de entrega no equivale a politica del SO. |
| CPU / MASTER | Identidad, contexto, cambio de dominio, IRQ, tiempo y autoridad | Plan de reparto, creditos, colas y decisiones de trabajo | Solo el mecanismo con privilegio entra; la politica evoluciona fuera. |
| Memoria | PTE, aislamiento, limites, retirar y acreditar recibos | Eleccion de arenas, asignadores y politica de cliente | Decidir un mapeo incorrecto afecta a toda la maquina. |
| PCI / DMA / IOMMU | Conceder dominio, invalidar, comprobar retirada y entrega | Driver, protocolo, colas y buffers concedidos | Saber manejar un aparato no da autoridad sobre todo el bus. |
| IPC | WAIT/INVOKE, identidad del extremo, memoria y caducidad | Mensajes tipados, servicios, formatos y fallos aislables | El texto y la solicitud de un cliente no son una credencial. |
| Red | Unicamente recursos de NIC, IRQ y DMA por contrato | REDZ, Ethernet/IP, TCP/UDP, TLS, HTTP, DNS y navegacion | Un paquete remoto nunca se convierte en operacion privilegiada. |
| Audio y GPU | Autoridad MMIO/IRQ/DMA y retirada | Mezcla, codecs, colas, render, VERRANO y shaders | No meter formatos ni compositor dentro del CORE. |
| Almacenamiento | Aislar recursos del dispositivo y proteger mapas | Sistema de archivos, ESTRATOS, persistencia, paquetes, rollback | El driver no decide que datos posee otro proceso. |
| Aplicaciones | Admitir el recurso segun contrato, contener el fallo | CASA/PROTON-X, ABI de aplicaciones, SDK, UI y lenguajes | Compatibilidad no hereda privilegios. |
| Telemetria | Exportar recibos acotados y medidores necesarios | CABINA, clasificacion, informes y SUPER GRAFO en HOST | Observar no concede; un dato inventado no puede gobernar una decision. |

**Un caso concreto encontrado:** `kernel/usb_b/active.inc` contiene supervisor y una seccion de CPL3; `kernel/usb_b/active20/monitor.inc` es cliente de Ring 3 dentro del arbol kernel. No se mueve ni se trata como codigo Ring 0 puro por el nombre. Su recibo influye en una decision del supervisor: se conserva revision estricta. La frontera se acredita por secciones ELF, puntos de entrada y sitios verificados, no por extensiones o carpetas.

**Presupuesto integrado actual:** RX 8164/8192 B, critico 4090/4096 B. Ninguna nueva ley documental consume bytes del CORE.

## 3. Tres ejes de seguridad distintos

**[carril]** es el riesgo de tocar un archivo (color de revision):

- ROJO: modifica autoridad, mapa, DMA, IRQ, retorno, privilegios, estado compartido o un enlace/contrato que pueda alterar esas propiedades. Leer entero, grafo de impacto, caso negativo y misma huella cuando solo se reorganiza.
- AMARILLO: medida, contador, panel o evidencia que puede convencer sin fallar; revisar sus consumidores y reproducir el dato. Cualquier cambio de alcance que afecte autoridad o layout asciende a rojo.
- VERDE: logica pura y acotada, sin autoridad ni veredicto critico, con contrato y pruebas que justifican el color. Nunca se asigna por conveniencia.

**[cuesta]** es el coste si falla, exactamente una clase: NADA, TAREA, APARATO, DATO, MAQUINA, PUERTA. Si hacen falta varias clases, revisar la costura; no partir sin conocer las dependencias. Instrumentar no contagia coste; decidir la autoridad si.

**[riesgo]** puede declarar varias clases: AJENO (datos de terceros), ESPEJO (dos jueces pueden discrepar), SILENCIO (resultado falso plausible), RELOJ (plazo o carrera), UNICO (evento no reversible). Son causas potenciales, no probabilidades estadisticas.

**[consumo]** conserva el vocabulario original: NADA (no inicia trabajo por cuenta propia), APAGA (reposo), APARATO (control del estado de un dispositivo), LATE (inicia reloj/bucle propio). NADA_ESTATICO identifica datos/enlazador que no ejecutan por si mismos; POR_ACREDITAR es una marca pendiente de esta auditoria, no una quinta clase valida para congelar. Las pistas HLT/POLL/TSC/puertos no sustituyen la atribucion de reposo. Quien arma el reloj declara el coste, no cada funcion llamada.

**Semaforo de evidencia**, distinto del carril: ROJO bloqueado por un fallo critico; AMARILLO experimento acotado o dato ausente; VERDE propiedad concreta verificada en el perfil. Un cambio de carril ROJO puede tener evidencia VERDE QEMU y continuar siendo ROJO para tocar. METAL se acredita por el mismo ELF fisico, no por un verde de la VM.

### Cobertura y guardian real

El [catalogo estricto](../../SQGrafo/carriles-ring0.json) enumera las **158/158 fuentes versionadas** del arbol kernel, con hash, familia, motivo, coste, riesgo, alcance real preliminar, pistas de ejecucion y clasificacion. Contiene 156 rojas y 2 amarillas (rotulos y datos de medida), 0 verdes. Se empieza conservador: no se fuerza verde a codigo supervisor sin una revision que pruebe que es puro; las 25 fuentes de unified estan identificadas por el candado. 138 fuentes tienen consumo pendiente de acreditar, las restantes corresponden a datos/enlace estatico. Esta es una clasificacion inicial de revision, no una nueva seguridad runtime.

Desde la raiz: `python -B LABORATORIO/GESTION/carriles.py`. El guardian exige 100% cobertura, motivos, vocabulario, huella actual y clausura coherente, y rechaza duplicados, fuentes sin ficha, cambios de hash, colores inseguros y medidas sin recibo. `--freeze` deniega congelacion; la integracion fisica se cierra por [closure](CIERRE-V1.md). No se editan cabeceras NASM ni manifiestos sellados para colorear.

## 4. Ciclos potenciales: distinguir antes de optimizar

| Medida | BMO-X original | Remastered |
| --- | --- | --- |
| Ciclos de dependencias detectados por SUPER GRAFO | 0 en 4056 aristas | 0 en 1267 aristas |
| Archivos indexados / leidos | 3831 / 2320 | 1195 / 635 en LABORATORIO/QEMU |
| Referencias sin destino local identificado | 8904 | 2242 |
| Ciclos CPU por fuente | Instrumentos historicos por caminos | Sin recibo por fuente o camino METAL nuevo; no inventar |
| Ciclos/bucles del programa | No deducibles del grafo estatico de dependencias | Revisar esperas, cuotas, reintentos y cancelacion por perfil |

El grafo es una aproximacion de referencias que entiende SUPER GRAFO, no una demostracion de ausencia de ciclos dinamicos, deadlocks ni fallos. Referencias externas o ambiguas no son necesariamente dependencias rotas. El inventario registra 0 ciclos detectados, no promete todos los ciclos posibles.

**Censo historico:** la puerta original registro 884 ticks TSC (~240 ns a 3,7 GHz en aquella muestra), y una muestra posterior estimaba ~976 puertas/s y ~0,02% de un nucleo para ese camino. No son resultados de Remastered. El libro historico corrigio mezclar TSC y ciclos del nucleo: TSC de base e instrucciones a frecuencia efectiva son unidades distintas.

Heredar sus cinco ejes, no sus numeros:

| Eje | Metro | Razón de medir |
| --- | --- | --- |
| Latencia | ticks TSC/op, nanosegundos y, si procede, ciclos de nucleo/op acreditados | El que espera una operacion paga el coste individual. |
| Medida | bytes RX/RW, tablas, pilas, margen y limites | Un binario ocupa espacio aunque nunca se ejecute. |
| Throughput | operaciones/s, bytes/s o frames/s | Lotes y colas pueden elevar caudal y empeorar latencia. |
| Cache | fallos/op, lineas accedidas y localidad | No confundir RAM ocupada con coste de memoria. |
| Energia | julios, vatios y grados con sensores y atribucion | Evaluar reposo y carga, sin tocar voltajes, firmware ni limites electricos. |

Coste por segundo = coste por operacion x frecuencia de disparo. El criterio historico de menos del 1% permite posponer optimizacion de rendimiento, no permisos, latencia critica, integridad ni contratos de seguridad. No estimar ciclos sumando instrucciones estaticas ni usar CPU-segundos de QEMU como ciclos de Ryzen. El informe actual de [MASTER timing](../../Reports/amd-master-timing.json) registra 324 rondas QEMU y 108 muestras por modo, no una medida METAL confirmada.

**Carriles de medida siguientes:** entrada/ABI, IRQ y WAIT, cambio de contexto, IPC, barrera de retirada, DMA, memoria, render, red, disco, audio y energia. Registrar unidad, operacion, frecuencia, muestras validas, p50/p95/p99, coste del propio metro, perfil/ELF, hardware y condiciones. Crear casos adversos, eliminar muestras invalidas segun protocolo y repetir. Hasta entonces los campos de ciclos/frecuencia del catalogo son null. Un ciclo de dependencias es un problema estructural; un ciclo de CPU es una unidad de coste; un ciclo de vida es una secuencia de estados.

## 5. Libros maestros: mapa de herencia por responsabilidad

Los titulos siguientes corresponden a los 20 documentos del directorio historico docs/maestro; sus rutas y huellas completas estan en el [censo](../../Reports/Mantenimiento/herencia-bmo-x-20261228.json). No se transplantan status ni permisos de la generacion anterior.

| Libro | Conocimiento que pasa a OSOO | Destino |
| --- | --- | --- |
| GENERACION_OM | Heredar con prueba, no arrastrar parches; metas por generaciones | Proyecto, HOST |
| RING3_MAESTRO | Censar privilegio efectivo; bajar politica sin romper contrato | Frontera Ring 0/3 |
| SMP_MAESTRO | Separar reparto, sincronizacion y medicion del paralelismo | CPU/MASTER |
| AXION_MAESTRO | Perfil de nucleos, reparto por necesidad, no valores arbitrarios | MASTER |
| DMA_MAESTRO | Delimitar vida del prestamo y cuando puede reutilizarse | Guardianes Ring 0 y drivers Ring 3 |
| IOMMU_MAESTRO | Limitar donde puede acceder un dispositivo | Ring 0, contrato de driver |
| IPC_MAESTRO | Mensaje acotado, propietario, marco y caducidad | IPC Ring 0/3 |
| SEGURIDAD_MAESTRO | Hash no autentica autor; autoridad no heredada | Admisión HOST/Ring 0, REDZ |
| AUTOCURACION_MAESTRO | Medir el fallo y recuperacion; contener y preservar estado seguro | Guardianes y servicios |
| EFICIENCIA_MAESTRO | Reposo, atribucion, medir antes de optimizar | MASTER, Cabina, controladores |
| OPTIMIZACION_MAESTRO | Correcto, medido, rapido; preservar presupuesto de cliente | Todos los carriles |
| RED_MAESTRO | Latencia por camino, tramas/colas y limites de comunicacion | REDZ y transporte Ring 3 |
| AUDIO_MAESTRO | Aislar plazos y datos de PCM; no inventar driver | Audio Ring 3 y concesiones |
| D3D12_MAESTRO | Censar ABI y distinguir simbolo de semantica | PROTON-X/CASA, Ring 3 |
| GPU_NVIDIA_MAESTRO | Conocer el limite real del firmware y backend | Investigacion GPU separada |
| NVIDIA_HISTORIA | Lecciones del hardware historico, no prometer nuevo driver | VERRANO |
| INTI_Y_LA_GPU | Cola, memoria y comandos, no confundir un registro con arquitectura | VERRANO / HOST |
| INTI_MAESTRO | Emision precisa y contrato de lenguaje, no cargar otro runtime en Ring 0 | Toolchain HOST; NASM sigue en Ring 0 |
| TITAN_MAESTRO | Construir apps pesadas y disponer de limites explicitos | Toolchain y Ring 3 |
| PYTHON_MAESTRO | Inventariar la superficie que exige un runtime antes de prometer portabilidad | HOST; compatibilidad Ring 3 futura |

El padre conserva su implementacion original y sus decisiones fechadas. La secuela elige NASM puro para el CORE actual, Rust y REDZ para servicios, y compatibilidad por contrato. Los 40 objetivos de OSOO permanecen en el README raiz, no en un nuevo binario. Aplicar primero la [preparacion METAL](../../CANDIDATOS/METAL/README.md).
