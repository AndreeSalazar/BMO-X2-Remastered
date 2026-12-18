# Reglas de ORQUESTADOR

ORQUESTADOR empieza con un Ring 0 propio, pequeno y medible. Del BMO-X2
original y de sus antecedentes se toman preguntas, contratos y evidencia. La
procedencia y la estrategia estan en [la revision de proyectos](Arquitectura/ESTRATEGIA-RING0-HOST.md).

[Indice por categorias](README.md) y [guardianes del NASM critico](GUARDIANES.md).

## Despertar

1. **Entrada.** Fijar un cargador UEFI provisional y su contrato. Probar en
   QEMU que el BSP llega a la entrada x86-64, usa una pila propia y deja
   una marca observable.
2. **CPU y fallos.** Instalar GDT, IDT y TSS minimas. Empezar por observar
   #UD. Incorporar #GP, #PF y #DF con el estado y la pila que necesitan.
3. **Memoria.** Reservar la imagen, las pilas y las tablas. Acreditar permisos
   de supervisor y usuario, codigo RX y datos RW/NX.
4. **Primer Ring 3.** Ejecutar un cliente nuevo desde CPL3. Exponer dos
   servicios sobre `SYSCALL`: **`WAIT = 0`** e **`INVOKE = 1`**.
   [Contrato de ABI](ABI.md).
5. **Tiempo.** El banco usa un segundo contexto para despertar al primero.
   QEMU comprueba tambien el vencimiento por IRQ si el emisor no coopera.
6. **Congelado.** Aplicar el [criterio de cierre](Rule-RING0.md#5-criterio-de-congelado).
   Conservar los mecanismos comunes en NASM permite que la interfaz grafica
   y los servicios evolucionen en Ring 3 con permisos revocables.

Cada corte debe responder que necesita Ring 3, cuanto ocupa y como se
observa su resultado. La entrada tiene hasta 512 bytes, cada modulo normal
hasta 2,048, y el conjunto hasta 8,192 de codigo y 57,344 de datos. El
presupuesto ASM congelado de 4,096 bytes forma parte del total de codigo.
Registrar pilas, tablas, BSS y demas reservas al medir la imagen enlazada.
Aplicar [semaforos y coste](SEMAFOROS.md). El verificador rechaza archivos
de codigo que superen 1000 lineas sin excepcion justificada y registrada.

NASM 3.02 ensambla todo el kernel. [Rule-RING0](Rule-RING0.md) fija el
contrato de escrituras, dependencias y control de flujo. Cada entrega registra
fuente, bytes, SHA-256, verificador y un caso negativo.
La evidencia avanza por `diseno`, `host`, `qemu`, `metal`, `congelado`.
La prueba fisica usa la misma imagen en el Ryzen 5 5600X. Solo `metal` y
`congelado` cuentan como funciona.

## HOST y Ring 3

Primero cerrar el [perfil de Ring 0](Rule-RING0.md#5-criterio-de-congelado).
El HOST v0 sigue ayudando a comprobar el kernel. La ampliacion para
aplicaciones se rige por [HOST](Ring3/HOST.md), [Rule-RING3](Rule-RING3.md)
y [PROTON-X y CASA](Ring3/PROTON-X-CASA.md). Estado de diseno.

El HOST en Rust recibira artefactos en el anfitrion de desarrollo,
comprobara el perfil y preparara la imagen o paquete. En el equipo de
destino, el cargador solicitara el mapa admitido y Ring 0 impondra
privilegios y capacidades. Ring 3 ejecutara aplicaciones y servicios.
Drivers, archivos, red, audio, UI y compatibilidad viven en Ring 3.

La admision depende del formato, el ABI y las dependencias reales del
artefacto. El nombre del compilador registra procedencia.

| Orden | Perfil de Ring 3 | Primera prueba |
|---|---|---|
| 1 | Cliente propio minimo con el ABI documentado | Entrada CPL3, llamada concedida, denegacion por capacidad y fallo contenido. |
| 2 | ELF64 estatico x86-64 freestanding de LLVM/Clang, GCC o `rustc` | C, C++ y Rust entran por el mismo contrato de memoria. Probar cada productor con secciones, entrada, permisos e identidad observables. |
| 3 | PE32+ x86-64 freestanding de MSVC y `clang-cl` con enlazador compatible | Fijar un perfil Win64 de entrada y una adaptacion al ABI propio. El primer cliente tiene dependencias declaradas y acotadas. |
| 4 | Runtimes y dependencias de aplicaciones | Abrir cada servicio, importacion, TLS, excepcion o runtime con su propio caso de prueba en Ring 3. |

Una herramienta que emite ELF64 o PE32+ puede sumarse cuando cumpla un
perfil comprobado. Un ejecutable general de Windows o Linux trae un contrato
de plataforma y bibliotecas que el destino debe implementar para admitirlo.
El HOST comienza por ensamblar y verificar la sonda `halt`. Sus perfiles
de admision de aplicaciones son cortes futuros.
