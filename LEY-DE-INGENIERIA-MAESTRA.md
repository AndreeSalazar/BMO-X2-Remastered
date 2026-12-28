# Ley de Ingeniería Maestra

**Autor y dirección arquitectónica: Eddi Andreé Salazar Matos**
Primera edición de trabajo · 28 de diciembre de 2026 · Lima, Perú
Sistematización y redacción documental asistidas por IA.

## Prefacio

Este tratado recoge las decisiones, reglas, técnicas y motivos desarrollados mediante BMO-X, BMO-X2 Remastered (OSOO), SUPER GRAFO, ULTRA-LinuX, Grafito, PlusD y Boddy. Su objetivo es que un ingeniero, un equipo o una herramienta de IA pueda entender qué se pretende construir, qué restricciones deben preservarse y cómo acreditar una solución. No es una certificación ni una afirmación de originalidad mundial. Las leyes históricas de FUERO se distinguen de las extensiones propuestas en esta edición; las propiedades pendientes no se presentan como logros.

**Ruta de lectura:** capítulos 2–6 para la disciplina de ingeniería; 7–10 para dirigir la IA y gestionar proyectos; 11–15 para experiencias y técnicas; 16–17 para referencias y aplicación práctica. El apéndice conserva el corpus histórico de BMO-X y su aplicación a OSOO.

## 1. Finalidad y principios

El problema precede al código. Una pieza se justifica por la necesidad que resuelve, no por su novedad, complejidad o cantidad de líneas. La máquina debe servir al usuario sin permitir que una aplicación adquiera autoridad indebida sobre otros recursos. PC Soberano expresa esta finalidad en BMO: libertad de uso en Ring 3, con una frontera que protege recursos y dominios. OSOO expresa la dirección arquitectónica: coordinar CPU, GPU, memoria, dispositivos y servicios, con contratos explícitos y presupuestos.

Las preguntas fundamentales son: ¿qué problema se resuelve?, ¿quién posee los recursos?, ¿qué se gasta?, ¿qué se pierde si falla?, ¿qué no puede cambiar?, ¿qué observación demuestra que se cumplió? Un objetivo no es evidencia de cumplimiento; una implementación no es una prueba suficiente; una prueba de laboratorio no es una garantía universal.

## 2. Constitución: las leyes heredadas de FUERO

Las familias de leyes L0 a L8b nacieron en el BMO-X histórico. Esta es su formulación aplicada, no una transcripción de todas sus versiones originales:

| Ley | Método | Motivo |
| --- | --- | --- |
| L0 | Metro, dato y guardián | Una optimización debe poder ser aceptada o rechazada objetivamente. |
| L1–L2 | Identificar unidad, componente, procedencia (MEDIDO, SILICIO, LITERATURA) y alcance | Una especificación no es una medición propia. |
| L3 | Declarar sacrificio | Mejorar caudal puede empeorar latencia; no ocultar compensaciones. |
| L4 | Probar el NO | Un guardián que nunca rechaza no ha demostrado su función. |
| L5 | Contratos fijos y hechos consultados | No adivinar topología, direcciones, capacidades o límites. |
| L6a–c | Dividir por responsabilidad, pregunta, estado y simetría | Evitar masas inseparables de código. |
| L6d | Comprobar identidad de migraciones | Una reorganización funcionalmente neutra debe reconstruir los mismos bytes o investigar la diferencia. |
| L6e–g | Clasificar coste, fuentes de fallo y carril | El peligro de tocar no equivale a la pérdida si falla. |
| L6h | Atribuir consumo a quien inicia trabajo | Un reloj no se multiplica por el número de funciones llamadas. |
| L6i–j | Negación inequívoca y errores semánticamente coherentes | No hacer que un error cambie de significado entre capas. |
| L7–L8b | Propiedad, jerarquía y dirección de dependencias explícitas | Una capa no debe inventar la autoridad de otra. |

El umbral de mil líneas físicas es una alarma de mantenibilidad en los proyectos que lo adoptaron. No convierte mágicamente un archivo corto en modular. Una excepción justificada vale más que una división cosmética que rompe un contrato. El principio es que cada módulo tenga una responsabilidad comprensible y una razón identificable para cambiar.

## 3. Los carriles y sus semáforos independientes

El **carril de cambio** describe el peligro de modificar una fuente. ROJO: cambia privilegios, mapas, DMA, IRQ, retorno, layout, sincronización o contratos críticos. AMARILLO: instrumentación, medida y evidencia que podría inducir una conclusión falsa. VERDE: lógica pura y acotada sin autoridad crítica, con pruebas y motivos. El color se eleva cuando cambia el impacto. No se fuerza verde por conveniencia.

El **coste de fallo** clasifica qué se pierde: NADA, TAREA, APARATO, DATO, MAQUINA, PUERTA. Los **riesgos** AJENO, ESPEJO, SILENCIO, RELOJ y UNICO identifican posibles causas de fallo, no frecuencia estadística. El **consumo** NADA, APAGA, APARATO y LATE distingue respuesta bajo demanda, control de reposo, control de dispositivo y ciclos propios; POR_ACREDITAR expresa incertidumbre, no permiso para congelar.

El **semáforo de evidencia** es independiente: rojo por bloqueo crítico; amarillo por alcance parcial o dato pendiente; verde para una propiedad comprobada en una revisión y entorno. Un código ROJO puede tener evidencia VERDE en QEMU. No se cambia su advertencia de revisión por haber pasado una prueba. Ni siquiera un verde METAL expresa seguridad absoluta.

La auditoría actual cubrió 158/158 fuentes del árbol kernel: 156 rojas provisionalmente, dos amarillas, cero verdes. No hay aquí 156 defectos demostrados: se clasificaron riesgos de modificación. Se conservan huellas, costes, motivos y alcance; el guardián exige cobertura e impide congelación prematura. Véase el catálogo enlazado en el apéndice.

## 4. Dividir Ring 0 y Ring 3 por autoridad efectiva

Ring 0 contiene los mecanismos que requieren privilegio: entrada y transiciones, identidad de CPU y contexto, mapas y aislamiento de memoria, admisión de recursos, interrupciones, concesión y revocación de acceso. Ring 3 contiene políticas, servicios y controladores de alto nivel: MASTER como estrategia de reparto, REDZ, protocolos de red, filesystem, composición, mezcla, compatibilidad y aplicaciones. HOST contiene construcción, auditoría y herramientas.

Un driver que comprende un dispositivo no necesita autoridad sobre toda la máquina. Un mensaje de red no es una credencial. Un panel que observa memoria no obtiene permiso para modificarla. El contrato debe declarar identidad, propietario, longitud, plazo, estado, presupuesto, errores y cierre. Los guardianes acreditan los límites, comprueban la denegación y verifican la retirada antes de reutilizar un recurso.

No se decide por directorios: se revisan los privilegios efectivos, secciones ELF, entradas y consumidores. En Remastered se encontró código CPL3 dentro del árbol kernel. Su ubicación no lo vuelve supervisor, pero un recibo que gobierna una decisión crítica merece revisión rigurosa.

El CORE integrado actual registra RX 8164/8192 bytes y presupuesto crítico 4090/4096 bytes. Es una limitación de este perfil, no una regla universal de tamaño de kernels. Si un cambio no necesita autoridad, debe plantearse fuera de esa frontera. Un núcleo pequeño mejora la posibilidad de inspección, pero no demuestra ausencia de bugs por sí mismo.

## 5. Orquestar CPU, GPU y dispositivos

MASTER debe conocer los trabajos, relaciones, plazos, colas, créditos y disponibilidad. Se reparte cuando existen tareas independientes o un fraccionamiento cuyo coste es razonable. Un hilo al 100 % no demuestra por sí solo que el planificador esté mal; puede corresponder a una sección serial, espera activa, límite de ancho de banda o trabajo ordenado. Se mide el camino crítico antes de dividirlo.

La preferencia del autor es ensayar la cooperación de uno o dos trabajadores adicionales cuando sea útil: sincronizar doce hilos sin una razón puede costar más que ejecutar el trabajo. La ley de Amdahl proporciona una comparación ideal para carga fija: S(N) = 1/(s+(1-s)/N). Si la fracción serial es 20 %, tres trabajadores darían como máximo aproximadamente 2,14 veces antes de costes adicionales. La meta es el trabajo útil, no mantener el procesador ocupado.

GPU: identificar recursos, colas, buffers, sincronización y backend; separar API, formato y hardware real. La propuesta VERRANO y BSF busca control explícito de este camino en BMO. Es diseño pendiente de backend físico, no una afirmación de rendimiento. Grafito usa Vulkan por sus posibilidades de control; medir es necesario para demostrar beneficios.

## 6. Medir antes de optimizar

Los cinco ejes de FUERO son latencia, medida, throughput, caché y energía. Registrar ns o ticks/op, p50/p95/p99, bytes RX/RW o RAM con significado preciso, operaciones/s, fallos de caché/op, vatios y julios/op cuando haya instrumentos válidos. El coste por segundo es coste por operación multiplicado por frecuencia de disparo. La regla histórica de posponer cargas inferiores al 1 % no exime de seguridad, integridad o plazo crítico.

Diferenciar ciclos de dependencias, bucles de ejecución y ciclos del núcleo de CPU. TSC no equivale necesariamente a ciclos de CPU a frecuencia efectiva. En el BMO-X anterior se registró una puerta de 884 ticks TSC; no se hereda esa cifra a Remastered. SUPER GRAFO detectó cero ciclos en los grafos auditados de 4056 y 1267 aristas respectivamente, con referencias no resueltas. No demuestra ausencia de deadlocks ni ciclos dinámicos.

Método experimental: fijar hardware, software, revisión y carga; registrar estado inicial, calentamiento, temperatura y caché; alternar orden si puede sesgar resultados; repetir; publicar dispersión, percentiles y datos inválidos explicados. Medir el coste de la instrumentación. Contrastar con una línea base y declarar qué mejora y qué empeora. Separar FPS del compositor, FPS jugables, frametime, input lag y carga de disco. Una cifra más alta no basta si el usuario recibe peor experiencia.

## 7. Dirección de IA: intención, ley, prueba y resultado

El autor decide qué construir, por qué, qué restricciones conservar, qué arquitecturas descartar y cómo aceptar un resultado. La IA puede investigar, comparar alternativas, producir implementación, diseñar pruebas y organizar documentos. Delegar ejecución no significa delegar sin condiciones la autoridad del diseño.

La conversación eficaz transforma una intención en un contrato. Ejemplo: «Quiero reducir el tiempo de carga. Mantén la misma escena, configuración y hardware; registra línea base y p95; no atribuyas FPS de QEMU a METAL, no cambies el compositor si el cuello de botella es almacenamiento, conserva el estado anterior». Eso permite al asistente actuar y al autor verificar.

Método de trabajo:
1. Leer README, reglas y recibos vigentes. Establecer qué está demostrado.
2. Censar impacto directo e indirecto, fuentes, contratos, dependencias y riesgos.
3. Proponer cambios pequeños por responsabilidad y orden de bloqueo.
4. Ejecutar dentro del alcance autorizado; no sustituir objetivos por tareas convenientes.
5. Aplicar pruebas positivas, negativas y de recuperación; registrar fallos.
6. Mostrar evidencia verificable, revisión, artefactos, límites y pendientes.

Un modelo no puede convertir una suposición en un hecho por explicarla con fluidez. Debe reconocer incertidumbre, consultar fuentes y abstenerse cuando no hay datos. Las decisiones del autor se distinguen de las contribuciones asistidas. La metodología procura que una IA futura, o un ingeniero humano, pueda continuar sin depender de una conversación que ya nadie recuerda.

## 8. SUPER GRAFO: conocimiento y cambios enlazados

La herramienta organiza archivos, símbolos, rutas, dependencias, recibos y huellas. Una cadena de impacto se expresa fuente → contrato → consumidores → pruebas → artefactos → evidencia. Indexar permite recuperar decisiones y determinar qué debe revisarse cuando una pieza cambia. Una referencia no resuelta puede ser externa, generada o una relación no comprendida: no se debe declarar inexistente.

Migración por fases: inventario antes, simulación de destinos, detección de colisiones, clasificación de referencias, aplicación coherente, comparación de hashes, reconstrucción, pruebas de consumidores. Proteger evidencias históricas; si se cambió un binario, conservarlo como variante hasta verificarlo. SUPER GRAFO ayuda a escoger qué verificar, no sustituye la prueba física.

Las agrupaciones persistentes de impacto mantienen tareas pendientes, aplicadas y verificadas, y marcan evidencia desactualizada si cambian las fuentes. SQLite conserva índice incremental y procedencia; las exportaciones JSON ayudan a enseñar o auditar. Un índice de conocimientos reutilizable debe registrar versión, fecha, origen y alcance, no acumular documentos sin distinguir su validez.

## 9. Ingeniería experimental y madurez

HOST comprueba lógica, construcción, pruebas deterministas y artefactos. QEMU comprueba ejecución en un huésped con dispositivos virtuales. METAL acredita propiedades en hardware físico bajo condiciones registradas. No son sinónimos. Catorce sondas físicas admitidas por separado no equivalen a un único arranque integrado. Una fotografía de arranque no demuestra throughput ni aislamiento de todos los dispositivos.

Un recibo completo indica objetivo, revisión, entorno, configuración, comando, hash, datos brutos, casos positivos y negativos, resultados y límites. Para admitir una versión, comprobar las propiedades requeridas, verificar recuperación, preservar respaldo y documentar lo pendiente. No borrar bloqueos de un manifiesto para obtener una etiqueta verde. Un commit local permite auditar; publicar o instalar es una decisión separada.

El README maestro contiene objetivos, razones, arquitectura, estado por perfil y enlaces a pruebas. Los porcentajes de líneas o bytes son composición, no porcentaje de finalización. Versiones 0.2 y 0.3 pueden tener metas diferentes. Medir madurez mediante hitos de salida verificables; priorizar lo que desbloquea funciones y reduce una incertidumbre fundamental. OFICIAL conserva pruebas y revisiones admitidas; LABORATORIO permite experimentar sin cambiar su significado.

## 10. Recuperación, modularidad y soberanía

Diseñar para evitar que un fallo pueda nacer fuera de sus fronteras es distinto de prometer que no existirán fallos. Limitar estados, propietarios y transiciones; negar por defecto cuando falte autoridad; mantener una ruta de cancelación y recuperación. Una revocación no está probada si queda permiso residual. Un rollback no está probado hasta restaurar y verificar el estado anterior.

En los proyectos que usan ESTRATOS o modelos transaccionales, el estado recuperable se preserva antes de promover un candidato. Simular pérdida de energía, interrupción y rechazo en laboratorio cuando corresponda. No confundir quitar un mensaje de error con corregir su causa. Evitar parches repetidos cuando un análisis de dependencias señala que la responsabilidad está mal distribuida. Conservar historia y pruebas negativas permite evaluar si el rediseño mejora de verdad.

## 11. Caso BMO-X y BMO-X2_R

BMO-X exploró un sistema en Rust y desarrolló FUERO, libros maestros e instrumentos. Remastered eligió una frontera NASM estricta y servicios separados: no porque cualquier código Rust sea defectuoso, sino porque el autor prioriza conocer y revisar directamente el mecanismo privilegiado y controlar su tamaño. El conocimiento se hereda con motivos, no los binarios, permisos ni cifras. Rust y otros lenguajes conservan su utilidad según el nivel de responsabilidad.

El inventario histórico fijó 190 documentos, 20 maestros, 94 planes, cinco FUERO y otros antecedentes. No todos los planes quedan abiertos automáticamente. En Remastered, 73 casos QEMU de unified y 14 sondas METAL independientes no permiten declarar una imagen integrada estable. El proyecto OSOO divide su camino en soberanía física, orquestación, conectividad y uso gráfico/diario; el README fija cuarenta objetivos.

## 12. Caso Cabina: cambiar estructura sin cambiar función

Objetivo del autor: organizar Cabina en aplicaciones Ring 3 sin aumentar Ring 0. SUPER GRAFO reconectó trece referencias y cinco archivos en la migración de Cabina (commit bffd486). Se repitieron dos perfiles Cabina en QEMU y Terminal conservó su ELF y recibió una nueva ejecución QEMU. Tres ELF de Grafito se reconstruyeron con hashes idénticos en HOST, sin arranque QEMU nuevo. Ningún byte adicional del CORE integrado ni nueva prueba METAL.

Este caso demuestra el método L6d dentro de su alcance: un mismo cambio produce obligaciones distintas para cada consumidor. Se admite únicamente lo acreditado. [Mantenimiento](LABORATORIO/QEMU/Doc/Mantenimiento/CARRIL-ESCRITORIO.md), [Cabina](LABORATORIO/QEMU/Reports/Mantenimiento/physical-cabina-migration-20261228.json), [Terminal](LABORATORIO/QEMU/Reports/Mantenimiento/terminal-cabina-migrated-20261228.json), [Grafito](LABORATORIO/QEMU/Reports/Mantenimiento/grafito-cabina-rebind-20261228.json).

## 13. Caso ULTRA-LinuX y Grafito: elegir por finalidad

Independencia arquitectónica, independencia del proveedor de paquetes y autoría de código son propiedades diferentes. ULTRA-LinuX reutiliza Linux y componentes upstream; Arch ha servido como proveedor de paquetes. Para sustituir ese proveedor se necesitan recetas propias, procedencia y firmas, dependencias, paquetes reproducibles, imágenes candidatas y recuperación. ULTRA PKG busca satisfacer estas obligaciones. No requiere reemplazar glibc si Steam y NVIDIA dependen de ella; en BMO, una ABI diferente responde a un objetivo distinto.

Grafito explora Vulkan y Wayland, pero Hyprland fue escogido temporalmente por su madurez práctica en juegos. Reducir memoria residente no demuestra una mejor experiencia si el frametime empeora. Se puede congelar un proyecto propio para dedicar recursos al cuello de botella que interesa. Para TUBO y SSD, comparar cargas físicas y presión de E/S con configuración equivalente; el compositor no explica automáticamente cuánto dura una pantalla de carga.

## 14. Caso PlusD: utilidad antes que catálogo

El motor debe resolver las necesidades del juego que se quiere comercializar. Un mapa grande o un teletransporte rápido no acredita un motor para cualquier producción AAA. Elegir una escena jugable acotada, definir estabilidad, recursos, persistencia y rendimiento, ensayar perfiles crecientes y conservar la frontera de los módulos. La división por responsabilidades y el límite de tamaño de archivos se aplican por impacto, no por estética.

Los assets de carácter experimental no se confunden con el juego oficial. Se documenta procedencia y permiso de uso, versión, escenario y perfil de render. El objetivo comercial no exige vender el motor; puede ser vender una obra construida con él. La decisión técnica sigue al producto.

## 15. Caso Boddy: evaluar inteligencia y herramientas sin exageración

Boddy explora agentes y modelos; SUPER GRAFO organiza conocimiento verificable. No llamar pesos propios a los de un modelo externo, ni tratar similitud de embeddings como porcentaje de verdad. Separar entrenamiento, validación y problemas nuevos. Si un estudiante mejora en ejemplos conocidos pero empeora en problemas nuevos, no se promueve por el resultado más favorable.

Distinguir aciertos, errores y abstenciones; medir coste, latencia, recuperación y generalización. Una herramienta determinista que verifica Python o encuentra un contraejemplo lógico puede ser más adecuada que la generación libre para ese trabajo. El resultado del motor de herramientas no equivale al resultado del modelo, y una metacognición funcional no demuestra consciencia. El método valora resolver el problema y acreditar el resultado, no utilizar más parámetros.

## 16. Referencias históricas y paralelos

La metodología tiene como origen documental FUERO y las decisiones de Eddi Andreé Salazar Matos. Las referencias siguientes permiten contrastarla con ingeniería previa; no se afirma influencia histórica directa ni cumplimiento o certificación formal:

- Gene M. Amdahl (1967), [Validity of the Single Processor Approach](https://doi.org/10.1145/1465482.1465560): límites del paralelismo por fracción serial.
- David L. Parnas (1972), [On the Criteria To Be Used in Decomposing Systems into Modules](https://doi.org/10.1145/361598.361623): dividir sistemas según decisiones y responsabilidades, no solo por flujo de ejecución.
- Jerome H. Saltzer y Michael D. Schroeder (1975), [The Protection of Information in Computer Systems](https://www.mit.edu/~Saltzer/publications/protection/): principios de protección y autoridad acotada.
- Red Team (2005), [The Many Faces of Systems Research and How to Evaluate Them](https://usenix.org/legacy/events/hotos05/final_papers/full_papers/red_team/red_html/paper.html): hipótesis reproducibles, experimentación y utilidad práctica.
- Michael Nygard (2011), [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions): conservar contexto, decisión y consecuencias.
- NASA, [Requirements Verification Matrix](https://www.nasa.gov/reference/appendix-d-requirements-verification-matrix/): conectar requisitos y verificación.
- SLSA, [Build provenance](https://slsa.dev/spec/v1.2/provenance): relacionar construcción, entradas y artefactos.
- Dmitry Duplyakin y colaboradores (2023), [Avoiding the Ordering Trap in Systems Performance Measurement](https://www.usenix.org/conference/atc23/presentation/duplyakin): controlar estado y sesgo de orden de experimentos.

Para el hardware, consultar especificaciones primarias AMD/Intel, buses y protocolos con revisión, capítulo y alcance. Una API, explicación de IA o artículo no otorga permiso sobre silicio ni demuestra comportamiento real.

## 17. Ficha de aplicación y criterio de cierre

| Campo | Pregunta |
| --- | --- |
| Objetivo | ¿Qué propiedad debe mejorar y por qué? |
| Base | ¿Qué revisión, perfil, medidas y recibos existen? |
| Invariantes | ¿Qué no puede cambiar, ni si la prueba positiva pasa? |
| Autoridad y alcance | ¿Quién posee los recursos? ¿Cuál es el carril, coste y riesgo? |
| Impacto | ¿Cuáles son los consumidores directos e indirectos? |
| Método | ¿Qué prueba positiva, negativa y de recuperación se exige? |
| Recuperación | ¿Cómo volver y comprobar el estado anterior? |
| Entrega | ¿Qué revisión y hashes se registran? ¿Qué falta? |

Instrucción reutilizable para dirigir IA: «Lee primero el README, las reglas, el grafo y los recibos vigentes. Define con evidencia el estado base. Censa el impacto, el carril y los contratos; conserva las invariantes especificadas. Resuelve el objetivo por responsabilidades, sin ampliar privilegios innecesarios. Si prometes una migración neutra, reconstruye y compara los artefactos. Prueba el sí, el no y la recuperación. Separa HOST, QEMU y METAL. Entrega resultados reproducibles, limitaciones y revisión; no publiques ni instales automáticamente».

Registrar además cada decisión: contexto, alternativas, opción elegida, motivos, consecuencias y condiciones para reconsiderarla. Una hipótesis que falla puede enseñar más que una etiqueta verde mal justificada. La ingeniería maestra no elimina la posibilidad de equivocarse: exige hacer el error localizable, demostrable, recuperable y corregible.

## Apéndice. Corpus de las reglas históricas y su aplicación

Se incorpora como anexo de referencia la documentación vigente de OSOO. Sus contratos particulares conservan su autoridad; las rutas se ajustan a la ubicación de este libro. No se presentan las 190 fuentes inventariadas como 190 documentos verificados experimentalmente. El inventario conserva rutas, títulos y huellas para consultar cada origen.


## OSOO: reglas heredadas, carriles y motivos

**Corte 28 de diciembre de 2026.** BMO-X2_R hereda conocimiento de BMO-X, no sus permisos, binarios, cifras, ni sus errores. La autoridad vigente sigue en [Rule-RING0](LABORATORIO/QEMU/Doc/Rule-RING0.md), [Rule-RING3](LABORATORIO/QEMU/Doc/Rule-RING3.md), [guardianes](LABORATORIO/QEMU/Doc/GUARDIANES.md), [ABI](LABORATORIO/QEMU/Doc/ABI.md) y [semaforos](LABORATORIO/QEMU/Doc/SEMAFOROS.md). Este libro complementa su gobierno sin cambiar los contratos sellados de unified.

### 1. De donde procede la herencia

SUPER GRAFO analizo el BMO-X historico (`BMO-X-x86-64`, revision `6076bdefefc67877419ca53633c6e40cb45fc92d`) y el taller Remastered. El [inventario historico](LABORATORIO/QEMU/Reports/Mantenimiento/herencia-bmo-x-20261228.json) registra las rutas, titulos, lineas y SHA-256 de 190 documentos: los 5 de FUERO, 20 libros maestros, 13 de identidad, 94 planes y otros 58 documentos de arquitectura, metas, evidencia y componentes. Catalogo automatico y lectura tematica no equivalen a validar todas las afirmaciones historicas.

Fuentes originales centrales: [FUERO, Meta-Kernel](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-KERNEL_HARD.md), [Meta-App](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-APP_HARD.md), [Meta-SDK](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/FUERO/META-SDK_HARD.md), [semaforo completo](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/docs/plan/PLAN_EL_SEMAFORO_COMPLETO.md), [censo de ejes](https://github.com/AndreeSalazar/BMO-X-x86-64/blob/6076bdefefc67877419ca53633c6e40cb45fc92d/docs/CENSO_DE_EJES.md). La revision local coincide con la referencia origin/main observada; la disponibilidad web no se prueba aqui.

#### Las leyes que sobreviven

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

Las 94 hojas de planes antiguos son antecedentes, no tareas automaticamente abiertas de Remastered. Reordenar por lo que desbloquea, corrige un dato engañoso, ya tiene prueba, requiere METAL o no bloquea nada. El [README raiz](README.md) conserva los 40 objetivos vigentes.

### 2. Los anillos se dividen por autoridad, nunca por directorio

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

### 3. Tres ejes de seguridad distintos

**[carril]** es el riesgo de tocar un archivo (color de revision):

- ROJO: modifica autoridad, mapa, DMA, IRQ, retorno, privilegios, estado compartido o un enlace/contrato que pueda alterar esas propiedades. Leer entero, grafo de impacto, caso negativo y misma huella cuando solo se reorganiza.
- AMARILLO: medida, contador, panel o evidencia que puede convencer sin fallar; revisar sus consumidores y reproducir el dato. Cualquier cambio de alcance que afecte autoridad o layout asciende a rojo.
- VERDE: logica pura y acotada, sin autoridad ni veredicto critico, con contrato y pruebas que justifican el color. Nunca se asigna por conveniencia.

**[cuesta]** es el coste si falla, exactamente una clase: NADA, TAREA, APARATO, DATO, MAQUINA, PUERTA. Si hacen falta varias clases, revisar la costura; no partir sin conocer las dependencias. Instrumentar no contagia coste; decidir la autoridad si.

**[riesgo]** puede declarar varias clases: AJENO (datos de terceros), ESPEJO (dos jueces pueden discrepar), SILENCIO (resultado falso plausible), RELOJ (plazo o carrera), UNICO (evento no reversible). Son causas potenciales, no probabilidades estadisticas.

**[consumo]** conserva el vocabulario original: NADA (no inicia trabajo por cuenta propia), APAGA (reposo), APARATO (control del estado de un dispositivo), LATE (inicia reloj/bucle propio). NADA_ESTATICO identifica datos/enlazador que no ejecutan por si mismos; POR_ACREDITAR es una marca pendiente de esta auditoria, no una quinta clase valida para congelar. Las pistas HLT/POLL/TSC/puertos no sustituyen la atribucion de reposo. Quien arma el reloj declara el coste, no cada funcion llamada.

**Semaforo de evidencia**, distinto del carril: ROJO bloqueado por un fallo critico; AMARILLO experimento acotado o dato ausente; VERDE propiedad concreta verificada en el perfil. Un cambio de carril ROJO puede tener evidencia VERDE QEMU y continuar siendo ROJO para tocar. METAL se acredita por el mismo ELF fisico, no por un verde de la VM.

#### Cobertura y guardian real

El [catalogo estricto](LABORATORIO/QEMU/SQGrafo/carriles-ring0.json) enumera las **158/158 fuentes versionadas** del arbol kernel, con hash, familia, motivo, coste, riesgo, alcance real preliminar, pistas de ejecucion y clasificacion. Contiene 156 rojas y 2 amarillas (rotulos y datos de medida), 0 verdes. Se empieza conservador: no se fuerza verde a codigo supervisor sin una revision que pruebe que es puro; las 25 fuentes de unified estan identificadas por el candado. 138 fuentes tienen consumo pendiente de acreditar, las restantes corresponden a datos/enlace estatico. Esta es una clasificacion inicial de revision, no una nueva seguridad runtime.

Desde la raiz: `python -B LABORATORIO/GESTION/carriles.py`. El guardian exige 100% cobertura, motivos, vocabulario, huella actual y clausura coherente, y rechaza duplicados, fuentes sin ficha, cambios de hash, colores inseguros y medidas sin recibo. `--freeze` deniega congelacion; la integracion fisica se cierra por [closure](LABORATORIO/QEMU/Doc/Arquitectura/CIERRE-V1.md). No se editan cabeceras NASM ni manifiestos sellados para colorear.

### 4. Ciclos potenciales: distinguir antes de optimizar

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

Coste por segundo = coste por operacion x frecuencia de disparo. El criterio historico de menos del 1% permite posponer optimizacion de rendimiento, no permisos, latencia critica, integridad ni contratos de seguridad. No estimar ciclos sumando instrucciones estaticas ni usar CPU-segundos de QEMU como ciclos de Ryzen. El informe actual de [MASTER timing](LABORATORIO/QEMU/Reports/amd-master-timing.json) registra 324 rondas QEMU y 108 muestras por modo, no una medida METAL confirmada.

**Carriles de medida siguientes:** entrada/ABI, IRQ y WAIT, cambio de contexto, IPC, barrera de retirada, DMA, memoria, render, red, disco, audio y energia. Registrar unidad, operacion, frecuencia, muestras validas, p50/p95/p99, coste del propio metro, perfil/ELF, hardware y condiciones. Crear casos adversos, eliminar muestras invalidas segun protocolo y repetir. Hasta entonces los campos de ciclos/frecuencia del catalogo son null. Un ciclo de dependencias es un problema estructural; un ciclo de CPU es una unidad de coste; un ciclo de vida es una secuencia de estados.

### 5. Libros maestros: mapa de herencia por responsabilidad

Los titulos siguientes corresponden a los 20 documentos del directorio historico docs/maestro; sus rutas y huellas completas estan en el [censo](LABORATORIO/QEMU/Reports/Mantenimiento/herencia-bmo-x-20261228.json). No se transplantan status ni permisos de la generacion anterior.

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

El padre conserva su implementacion original y sus decisiones fechadas. La secuela elige NASM puro para el CORE actual, Rust y REDZ para servicios, y compatibilidad por contrato. Los 40 objetivos de OSOO permanecen en el README raiz, no en un nuevo binario. Aplicar primero la [preparacion METAL](LABORATORIO/QEMU/CANDIDATOS/METAL/README.md).

**Fin de la primera edición de trabajo.**
