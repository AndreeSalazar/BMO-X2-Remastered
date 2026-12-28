# Estrategia para iniciar Ring 0 y HOST

Revision inicial del 11-12-2026. Este documento conserva la propuesta
anterior, en la que CASM iba a emitir el producto. ORQUESTADOR usa NASM
para todo Ring 0 segun [Rule-RING0](../Rule-RING0.md). Los hallazgos
sobre el banco describen el estado anterior a HOST v0.

Alcance: arranque x86-64, CPU, memoria, excepciones,
ABI y tiempo. Los proyectos anteriores aportan contratos y evidencia. El
codigo, el manifiesto y las pruebas de Remastered nacen en este arbol.

## Decision propuesta

Usar **NASM 3.02 para probar cada mecanismo que CASM K0 aun no puede emitir**.
Empezar con sondas pequenas y conservar los bytes y las observaciones de CPU.
Usar esas sondas como referencia al implementar las puertas K0. Probar cada
mecanismo por separado evita mantener un segundo kernel completo durante la
transicion.

Construir un **HOST propio en Rust** como CLI de desarrollo en Windows. HOST
ensambla, invoca el verificador independiente, prepara la imagen, ejecuta las
pruebas y conserva evidencia. NASM y CASM generan los bytes del invitado.
El cargador entrega el control al kernel. El cliente de Ring 3 prueba el ABI
desde CPL3. Esas cuatro piezas tienen artefactos y responsabilidades distintos.

El contrato vigente reserva CASM para el producto y permite hasta 4,096 bytes
de ASM congelado para entrada, GDT/IDT, CR/MSR, SYSCALL y cambio de contexto,
dentro del presupuesto total de codigo. Convertir NASM en el emisor
permanente de todo Ring 0 seria una decision de arquitectura del propietario
que debe quedar escrita en [AGENTS.md](../../AGENTS.md). Esa ruta elimina la
dependencia de K0 para publicar el kernel y deja en el proyecto el coste de
mantener en ASM los contratos de memoria, ABI y contexto. La propuesta de este
documento sigue la ruta NASM de laboratorio y CASM de producto.

## Que aporta cada proyecto

| Origen y revision observada | Evidencia revisada | Aplicacion en Remastered |
|---|---|---|
| **ULTRA-LinuX**, `77f9af3` | Distribucion sobre Linux. CASM Native se autocompila en Linux. El adaptador freestanding separa texto y datos, comprueba permisos y prueba trampas bajo QEMU con Linux. Su contrato reserva 8,454,144 bytes de datos y al menos 1 MiB de pila. `ASM/laboratorio` contiene un banco de ABI. | Tomar el metodo de reproduccion, el contrato explicito de segmentos y los vectores negativos. El perfil Native tiene un ABI y unas reservas propios. Disenar K0 para el presupuesto de Remastered. [Autocompilacion](../../../../../ULTRA-Linux/ULTRA-LinuX/CASM/AUTOCOMPILACION.md) y [freestanding](../../../../../ULTRA-Linux/ULTRA-LinuX/CASM/native/FREESTANDING.md). |
| **BMO**, `6076bdefe` | BMO-X documenta la cadena UEFI, Ring 0 y Ring 3 en el Ryzen 5 5600X. VALKYRIE-ABI comprueba en el anfitrion el acuerdo sobre la interfaz. El sistema usa INVOKE, WAIT y capacidades. | Adoptar la prueba de ambos lados del ABI y la separacion de la politica comprobable en host. Definir numeros, registros, errores y derechos propios antes de prometer compatibilidad. [Arquitectura](../../../../../BMO/ARQUITECTURA.md), [VALKYRIE-ABI](../../../../../BMO/VALKYRIE-ABI/README.md) y [evidencias fisicas](../../../../../BMO/docs/evidencia/README.md). |
| **BMO-X2**, `d04f5ed` y cambios locales del 11-12-2026 | Genesis registra 7/7 casos QEMU. El banco de ABI prueba CPL3 e INVOKE/WAIT con una puerta ASM ensamblada por LLVM. El perfil local `ring0-data-0.1` emite 40 bytes para cinco descriptores de GDT, con IR y verificador independiente en host. El perfil aun carece de carga de GDT, TSS y arreglos. HOST hoy usa Python para inspeccion y empaquetado SBEF. | Reescribir los contratos minimos y repetir los casos con artefactos de Remastered. Usar el vector de GDT como referencia documental para disenar un caso propio de layout. Posponer SBEF y admision PE hasta demostrar el primer cliente. [Genesis](../../../../../BMO-X2/kernel/boot/genesis/evidence/qemu.json), [puerta ABI](../../../../../BMO-X2/kernel/syscalls/README.md), [GDT](../../../../../BMO-X2/Reports/ring0-data-gdt.json) y [HOST](../../../../../BMO-X2/tools/host/README.md). |
| **TALK-CPU x86-64**, `b5b8e881a33ffb8a9af4f63285dbfa6c0ae47e87` segun el registro del padre | El enlace a `main` y la API de GitHub fueron inaccesibles durante la revision. La procedencia local describe Puente_Metal, FAGRAW64 y la entrega RDI/R15. Los cuatro HEX conservados en BMO-X2 coinciden con los SHA-256 de origen registrados. El 7/7 corresponde a Genesis ejecutado en BMO-X2. | Usar la distincion entre arranque desde reset y entrega UEFI, y registrar estado CPU, pila y resultado por etapa. Para v1 seguir la ruta Limine ya propuesta. Queda pendiente cotejar el registro con el arbol actual de TALK-CPU. [Origen remoto](https://github.com/AndreeSalazar/TALK-CPU-x86-64/tree/main), [procedencia del puente](../../../../../BMO-X2/heritage/bridge-origin.json) y [contrato Faggin](../../../../../BMO-X2/contracts/FAGGIN.md). |

Los enlaces relativos a los proyectos vecinos funcionan con la disposicion
actual del taller. La evidencia de esos proyectos corresponde a sus propias
imagenes. Cada corte de Remastered publica su identificacion y evidencia.

## Punto de partida y deudas del banco local

- **v0 tiene evidencia de host.** NASM 3.02 produjo dos veces `FA F4 EB FE`
  a partir de `halt.asm`. Ambos binarios tienen 4 bytes y SHA-256
  `9a545e0ea6252ff15db95ea87d4f4cb060402fe28277a6ca39448cab6a88af85`,
  igual al informe previamente guardado. Es una prueba de emision plana.
  [Informe v0](../../Reports/ring0-halt.json).
- Se encontro QEMU 11.1.0 y Rust 1.99.1. Python 3.12.14 esta disponible en
  el runtime local, fuera del PATH de este proceso y sin Capstone instalado.
  La autoprueba actual de Capstone quedo pendiente. Preparar un Python
  reproducible para el banco y registrar la version de Capstone.
- `build.ps1` usa `--only` por modulo. La suma del verificador solo abarca
  la seleccion, por lo que el build no aplica el limite global a varios
  modulos. `max_data_bytes` esta declarado y aun carece de comprobacion.
  Los topes v1-v6 de [RING0.md](RING0.md) suman 9,216 bytes, 1,024 por
  encima del limite de 8,192. Son techos individuales que compiten por
  el mismo total. El presupuesto real se cierra con la imagen enlazada.
- El SHA-256 y los bytes quedan en el reporte, pero el manifiesto aun carece
  de identidad esperada y caso negativo por modulo. Una segunda emision
  identica demuestra repetibilidad local. Para detectar una sustitucion,
  comparar tambien contra la identidad admitida por el manifiesto.
- La lista de mnemonicos basta para el alcance de v0. Antes de aceptar un
  ELF, verificar los bytes ejecutables y sus limites de instruccion en la
  imagen final, los operandos relevantes y los destinos de control del
  contrato. Medir tambien datos inicializados, BSS y reservas de Ring 0
  (pilas, tablas y diario). Declarar que aporta temporalmente el cargador,
  cuanto se conserva tras la entrega y cuanto cuesta la alineacion.

## Secuencia de trabajo

| Corte | Entrega y prueba de cierre |
|---|---|
| **HOST v0** | Una CLI de Rust recibe rutas de NASM y Python, valida las versiones, ensambla `halt` en un directorio propio y llama a `verify.py`. Dos emisiones coinciden con el SHA-256 esperado. Un binario alterado se rechaza. La CLI propaga fallos y registra versiones, comandos, tamanos y huellas. |
| **v1 / entrada** | Fijar version de Limine, revision del protocolo, enlace ELF64 y contrato de entrada. Contar la entrada dentro de 512 bytes. En QEMU/UEFI observar el marcador, el punto de entrada y RSP dentro de la pila propia. Probar una respuesta obligatoria ausente o invalida con un diagnostico acotado. El montaje para QEMU usa archivos de trabajo. [Protocolo Limine](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md). |
| **v2-v3 / CPU y excepciones** | BSP, GDT/IDT/TSS propias y estado CPU observado. Probar primero #UD con registro del vector y RIP, luego #GP, #PF y #DF con su contrato de pila. Registrar las reservas y conservar una via de diagnostico incluso cuando falle el invitado. |
| **v4 / memoria** | Reservar imagen, pilas y tablas usando el mapa entregado. Verificar los rangos y la transicion de tablas. Mostrar una pagina de usuario valida y un acceso denegado por permisos. Acreditar RX para codigo y RW/NX para datos donde corresponda, y mantener esos permisos al sustituir los mapas del cargador. |
| **v5 / ABI** | Un cliente minimo desde CPL3. Registra una llamada valida, una denegacion por capacidad y un fallo del cliente contenido. Incorporar WAIT cuando exista un caso que demuestre el plazo o el despertar. Mantener el parseo de ejecutables, los servicios y la politica fuera de Ring 0. |
| **v6 / tiempo** | Medir una interrupcion de temporizador y el retorno a un contexto. Agregar el segundo contexto cuando una prueba de Ring 3 necesite el cambio. |

La primera entrega util es **HOST v0 con el `halt` actual**, seguida de
**v1 arrancable en QEMU**. En paralelo, K0-M1 puede usar un registro de datos
con layout propio como vector de referencia. v1 fija el contrato que debera
cumplir tambien la salida CASM cuando madure su enlace. La entrada de producto
puede quedar en el nucleo ASM congelado si cumple su contrato.

Para trasladar un mecanismo de NASM a CASM se ejecuta la misma prueba de
comportamiento con ambos emisores. Se exige igualdad de bytes para vectores
con codificacion canonica (por ejemplo, descriptores), y equivalencia del
contrato para secuencias de instrucciones que admitan otra codificacion.
La salida CASM conserva fuente, IR, bytes, verificador y caso negativo.

Cada entrega conserva el SHA-256 de la imagen de arranque, los artefactos que
la componen, las versiones y el registro de pruebas. Un resultado en QEMU
avanza a `qemu`. Repetir la misma imagen en el Ryzen 5 5600X permite evaluar
`metal`. Solo `metal` o `congelado` cuentan como funciona.
