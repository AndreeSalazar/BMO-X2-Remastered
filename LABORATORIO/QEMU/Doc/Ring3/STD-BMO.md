# std-bmo: SDK nativo de Ring 3 (diseno)

`std-bmo` seria el nombre del paquete y `std_bmo` el nombre en Rust.
Es una biblioteca cliente de BMO sobre `core`, con `alloc` opcional
cuando exista un asignador soportado. No es un port de `std`, una capa
Win32, un filesystem ni un nuevo runtime en Ring 0. Esta nota no reserva
numeros de operacion, permisos o selectores.

## Que tomar de Windows (y de Rust sobre Windows)

Hay capas distintas: [Rust std](https://doc.rust-lang.org/std/) da a
la app tipos, colecciones, errores, archivos, tiempo, hilos, sincronizacion
y red; [Win32](https://learn.microsoft.com/en-us/windows/win32/apiindex/windows-api-list)
ofrece las primitivas del sistema, IPC, dispositivos, ficheros, memoria
y procesos, ademas de otras familias como graficos y administracion.
No hace falta llevar todo eso a BMO a la vez ni meterlo en el supervisor.

| Referencia | Decision propuesta para BMO |
| --- | --- |
| [Handles propietarios y prestados](https://doc.rust-lang.org/std/os/windows/io/) | Tipos nativos que distingan propiedad, prestamo y derecho. El entero no es autoridad publica. |
| [Objetos de sincronizacion](https://learn.microsoft.com/en-us/windows/win32/sync/synchronization-objects) | Espera con plazo y cancelacion explicita; usar un reloj monotono del proveedor, no el reloj de pared. |
| [Puertos de completado](https://learn.microsoft.com/en-us/windows/win32/fileio/i-o-completion-ports) | Inspiracion para agrupar recibos, no copiar IOCP. Separar aceptado, completado y prestamo reutilizable. |
| [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects) | Idea posterior para cupos y ciclo de vida de grupos, no autoridad global. |
| [Topologia CPU](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformationex) | Mostrar topologia como diagnostico. Las apps no asignan APIC ni eligen hermanos SMT. |

## Fronteras

1. **Aplicacion:** Rust usa clientes con tipos; C/C++/COBOL pueden
   consumir adaptadores propios cuando el contrato este probado. Para C,
   usar enteros de ancho fijo y layout documentado; probar extremos y
   layout cruzado. No exportar tipos Rust como ABI entre lenguajes.
2. **SDK Ring 3:** no concede recursos. Traduce errores, valida formas
   y conserva los prestamos dentro de su ciclo de vida. El envoltorio
   Rust no sustituye la comprobacion de tipo, derecho o generacion.
   El cierre explicito devuelve su resultado; abandonar un objeto no
   acredita que una operacion asincrona termino ni que el bufer es libre.
3. **Proveedor Ring 3:** aplica foco, cuotas, colas y politica. Umbrales
   de CPU, prioridad de input/audio y decisiones de reparto no pertenecen
   al SDK. PROTON-X traduciria expectativas ajenas encima del sistema,
   separado de la API nativa.
4. **Ring 0:** mantiene [WAIT/INVOKE](../ABI.md#una-instruccion-dos-servicios)
   y la autoridad de los handles. El mensaje de control referencia el
   prestamo; ni la imagen, ni el audio ni un archivo viajan palabra por
   palabra en INVOKE. No adoptar formatos de Windows en el supervisor.

## Primer corte, no la lista de promesas

- **v0 experimental:** `error`, `handle` y un solo cliente `surface`.
  Usar el [contrato existente](CONTRATOS-REUTILIZABLES.md#prioridad-1-cuadros-completos);
  no migrar todo Doom de una vez. Probar A/B/C, rechazo de generacion
  antigua, permiso equivocado y entrega diferida. El recibo refleja lo
  que el backend sabe: no llamar page flip a una copia de filas.
- **Luego:** `time` monotono y plazos, `io` lectura de objetos
  identificados, `input` por foco, `audio` con acuse de consumo.
  Procesos, red, persistencia, GPU, asignador general y un port real de
  Rust std entran por demanda y con evidencia propia.
- Cada alta necesita un cliente real, un caso negativo sin cambios al
  recurso, y pruebas que demuestren el fin del prestamo. El backend host
  sirve para desarrollar; QEMU y metal tienen etiquetas distintas.

## Ryzen sigue por su carril

El primer uso candidato para `work` es el [compositor por bandas](../Metal/MASTER-BANDAS.md).
Una peticion describe un lote de trabajo util, su plazo y sus prestamos;
no pide un numero fijo de CPU. MASTER puede ejecutarlo localmente si
despachar cuesta mas, repartir hasta cinco trabajadores en nucleos
fisicos distintos con MASTER en el sexto, y probar SMT si las medidas
justifican la ganancia. Mantener serial la simulacion de Doom.

Antes de exponer esa API, comparar 1/5/10/11 en el mismo perfil invitado
y con el mismo cuadro. Verificar los pixeles contra el oraculo, medir
p50/p99 desde la entrega hasta la ultima banda confirmada y por separado
la latencia del input hasta su efecto. Repetir bajo carga de audio si
ese perfil la soporta y contar perdida o falta de evidencia por separado.
Cinco es la primera hipotesis paralela, no una configuracion congelada.
No sustituir la prueba fisica ni cambiar el menu PAUSE/REPOSO.
