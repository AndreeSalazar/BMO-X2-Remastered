# Despertar UEFI y primera frontera CPL3

Estado `qemu`. EDK2 inicia Limine 12.11.3 con revision base 3 del
[protocolo](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md).
El BSP usa la pila propia, dibuja 48 x 24 pixeles turquesa y retira el
mapa de Limine. La [memoria](../../kernel/memory/CONTRACT.md) y la
[puerta de usuario](../../kernel/abi/CONTRACT.md) tienen perfiles fijos.

| Medida de la imagen enlazada | Bytes |
|---|---:|
| Entrada | 247 / 512 |
| Memoria, CPU, fallos, ABI y tiempo | 381 + 23 + 215 + 710 + 503 |
| IRQ, estado extendido y recuperacion | 293 + 130 + 149 |
| Contencion de fallos de B y controles numericos | 177 |
| Codigo NASM, todo clasificado critico | 3,900 / 4,096 dentro de 8,192 |
| Estado de Ring 0 con alineacion, 3,040 inicializados | 4,096 |
| Pilas BSP, IST1 e IST2 | 12,288 |
| Siete tablas de paginacion | 28,672 |
| Dominio AMD-Vi e IRQ de dispositivo, ya incluidos arriba | 734 + 338 |
| DTE, hoja y cola en la variante USB | 12,288 |
| Datos de Ring 0, maximo en perfil USB | 57,344 / 57,344 |
| Cliente Rust, codigo y reserva total con dos pilas en perfil ABI | 2,041 / 12,288 |
| Driver Rust con pila y DMA en perfil USB | 4,837 / 16,384 |
| Imagen total en RAM en ambos perfiles | 77,824 |

Los dos enlaces deben ser identicos. El banco arranca dieciocho veces por topologia TCG.
Identifica cada variante con su SHA-256. La sonda de autoridad sustituye una
pagina de usuario. Todas las variantes conservan el codigo NASM. La variante de doble fallo tambien
retira el bit presente de la puerta #GP. Las dos negativas de entrega
alteran solo la solicitud indicada.

| Caso | Evidencia exigida |
|---|---|
| Normal | KU, #UD en BSP, marco de 40 bytes |
| Selector 0x48 | KG, #GP en BSP, error 0x48 |
| Lectura de guarda | KP, #PF en IST1, CR2 = 0xffffffff80002ff8, error 0 |
| BSP agotada al entregar #GP | KP, #PF en IST1, misma guarda, error 2 |
| #GP sin puerta presente | KD, #DF en IST2, error 0. RIP solo diagnostico |
| Cliente Rust | Dos pilas fisicas con dieciseis respuestas cada una. KP final, #PF de CPL3, error 5 |
| Autoridad | 32 llamadas, KU por #UD en CPL3, marco, tabla completa y evento verificados |
| Emisor bloqueado | 16 eventos HID sinteticos, bucle en CPL3, IRQ0 sobre IST3 y timeout en A |
| Emisor con fallo | #PF de B, cancelacion de WAIT, progreso de A y diario independiente |
| Emisor con UD2 o HLT | Dos casos, #UD sin error y #GP con error cero en RSP0. A conserva su marco y termina las llamadas. |
| Emisor con division, pila o x87 | #DE sin error, #SS con 0x30 y #MF sin error. El receptor conserva su estado. |
| Emisor con AC o SIMD | Registrar por separado el vector solicitado, el recibido y el RIP. Si se alcanza UD2, queda pendiente el vector. |
| Sin framebuffer | F antes del marcador |
| Sin base de imagen | KM, CR3 original y diario vacio |

Se observan GDTR, IDTR, TR, CS y los marcos en memoria. Las excepciones
con error ocupan 48 bytes. El monitor QMP compara las 3584 entradas de
paginacion en los dieciseis casos con tablas activas. La imagen normal termina
en #UD intencional. El banco usa un BSP. Solo el emisor B entra con IF=1
durante la espera. Los casos de interrupcion y fallo usan el selector 5
y un segundo byte de prueba con valores 0, 1 o 2. Las siete sondas de
[excepcion de B](../../tools/core/fault_contract.py) usan 1 y cambian una
secuencia conocida desde 0x400210. Solo #SS prepara ademas un descriptor
de datos no presente en la copia de la GDT de esa variante. El valor 3 corresponde
al [perfil USB](../Dispositivos/USB-Q35.md) separado que ejecuta el checkpoint. La pila B
cambia de propietario antes del arranque de ese perfil.
[Informe](../../Reports/ring0-entry.json) y [captura](../../Reports/ring0-entry.png).

## Repetir

Con rustc 1.99.1 y el destino x86_64-unknown-none, NASM 3.02, LLVM LLD, QEMU con EDK2 y Python con Capstone 5.0.7, desde
la raiz del proyecto. El cargador se descarga al directorio local `build`.
El script acepta `--nasm`, `--linker` y `--qemu` si se instalaron en
otras rutas.

```powershell
New-Item -ItemType Directory -Force build/limine | Out-Null
$manifest = Get-Content kernel/manifest.json -Raw | ConvertFrom-Json
$version = $manifest.bootloader.version
$archive = 'build/limine/limine-binary.tar.gz'
$url = "https://github.com/Limine-Bootloader/Limine/releases/download/v$version/limine-binary.tar.gz"
Invoke-WebRequest $url -OutFile $archive
if ((Get-FileHash $archive).Hash -ne $manifest.bootloader.archive_sha256) {
    throw 'SHA-256 de Limine distinto del manifiesto'
}
tar -xf $archive -C build/limine limine-binary/BOOTX64.EFI
python -B -m tools wake --efi build/limine/limine-binary/BOOTX64.EFI
```

La corrida imprime su directorio en `build/host`. Ahi deja `entry.elf`,
`boot.json`, los registros y las capturas de cada caso.

### Repeticion con WHPX

El modo `--whpx` del checkpoint agrega siete arranques sin USB con
aceleracion de hardware en Windows. Requiere WHPX disponible. El banco
coteja los ELF, la cadena de arranque, el vector real y las respuestas
de A. Ver [criterios por vector](../../kernel/fault/CONTRACT.md).
La prueba adicional permanece en estado QEMU. Sin esa opcion se puede
repetir TCG por separado omitiendo `--record` para preservar el informe.

## Diagnostico independiente

Tras completar `python -B tools/checkpoint.py --whpx --record`, usar el
directorio de la primera corrida que imprime el banco. Sustituir el
nombre de ejemplo por el real.

```powershell
python -B -m tools diagnostic build/host/uefi-XXXXXXXX --record
```

El [ensayo](../../tools/boot/diagnostic.py) vuelve a verificar el ELF normal,
sus dependencias, el segundo enlace y la huella de Limine. Crea una
carpeta temporal independiente y prueba en QEMU la seleccion de
`\EFI\BMO-X2\BOOTX64.EFI` mediante la consola de OVMF. El archivo
`startup.nsh` es exclusivo del banco virtual. El ensayo no escribe
en particiones fisicas ni modifica las variables del firmware real.

La unidad de distribucion son solo los tres archivos del directorio
`EFI/BMO-X2` publicado por el ensayo. Verificar sus SHA-256 contra
[el informe](../../Reports/diagnostic.json) tras copiarlos. No mezclar
perfiles ni sustituir otros cargadores. La [configuracion local](../../kernel/boot/diagnostic.conf)
elige al instante el unico ELF de diagnostico. El menu del firmware
permanece disponible. La entrega sigue dependiendo de Limine 12.11.3.
El ensayo no instala un sistema en disco y no tiene interfaz para salir.

Una particion FAT32 de datos puede no aparecer en el selector de
archivos del firmware. Conservar el tipo de particion, orden de arranque
y politica de firmas existentes. Si el firmware no la ofrece o rechaza
el cargador, queda pendiente la prueba fisica. No contar como metal
una copia de archivos, una comparacion de huellas ni un arranque de QEMU.

## Ocho marcas

La [foto](../../Reports/metal-677ffd5.png) del propietario muestra las ocho
marcas del perfil de `677ffd5`. El [registro](../../Reports/metal-677ffd5.json)
conserva las huellas verificadas despues de la prueba. El arranque fue
observado una vez. No hay lectura independiente de registros en metal.
La [cuenta de la imagen](../../Reports/boot-cost.json) identifica el ELF.
La [revision de plataforma](PLATAFORMA.md) explica el siguiente paso.

La [leyenda](../../REFERENCE.es.md#diagnostico-bmo-x2-junto-a-otra-instalacion)
enumera los hitos. El ultimo bloque visible da un limite inferior al
progreso. Sin imagen hay que distinguir la seleccion UEFI, la entrega y
el formato de pantalla. Con una sola marca pueden faltar las condiciones
de paginacion, el formato ampliado o el desplazamiento HHDM. Cinco a siete
se pintan durante la misma llamada tras diez respuestas. El sexto comprueba
el estado de la concesion y el septimo lee el vencimiento previo. El banco
comprueba las respuestas completas por separado. No inferir la causa de
una parada solo por el numero de bloques.

El propietario informo una marca fisica del perfil anterior de `7ba489f`.
El ELF de referencia tenia SHA-256
`392c5704afc9b708637f3020ed088b6c89ee9feefdbb40b294f699b5dd03a0f5`.
La observacion acredita entrada, toma de pila y dibujo. No identifica
la excepcion posterior. Registrar para cada nueva prueba la huella de la
imagen instalada, equipo, modo de pantalla, numero de marcas y foto.
No transferir evidencia de una version a otra.

### Que se ejecuta y que cuesta

- [visual.asm](../../kernel/probes/visual.asm) sustituye en una copia del ELF
  el intervalo de codigo [2651,3723) de dominio e IRQ de dispositivo y
  [1719,1725) de la suspension. El resto sigue fijado por el ELF normal.
  Son 1078 B incluidos en 3900 B, con relleno HLT para preservar destinos.
  El desvio NASM devuelve pendiente sin armar el PIT ni lanzar al emisor.
  El cliente conserva su codigo Rust y las dos puertas WAIT e INVOKE.
- Solo este perfil mueve el final de las peticiones de 152 a 320 y coloca
  HHDM en [272,320) de la pagina de estado. Mantiene intacta la GDT.
  Selecciona la sonda CPL3 en el byte 537. Los 88 B [336,424) contienen
  fila, paso, pagina fisica, cuenta y siete muestras TSC. El cargador y
  sus descriptores forman parte de la base de confianza de este ensayo.
- Antes de cambiar de mapa se verifica ancho de 512 pixeles o mas, paso
  de 2048 a 16384 B multiplo de cuatro, HHDM alto alineado, extremo
  fisico representable y ausencia de solapamiento con imagen y raiz
  anterior. La PT supervisora desde el indice 16 cubre las paginas
  contiguas entre la fila 16 y los primeros 512 pixeles de la fila 39.
  El redondeo a pagina incluye margenes. PTE con P, RW, NX, PWT y PCD,
  sin U/S. El alias queda reservado hasta la parada terminal. No se
  reutiliza la memoria ni se entrega una direccion de pantalla al cliente.
- Cada bloque escribe 4608 B. A 800x600 con paso 3200 se mapean 19 paginas
  prestadas, 76 KiB de apertura de pantalla. La reserva del ELF permanece
  en 19 paginas fisicas incluyendo usuario y marcos inactivos. Ambas
  cantidades se contabilizan por separado. No hay nuevas paginas privadas.
- BSP con IF y DF a cero. La rutina de dibujo consume RAX, RCX, RDX, RSI,
  RDI y flags. Se entra con pila alineada antes de CALL. Picos del dibujo
  de 8 B sobre la pila inicial, 72 B con el marco SYSCALL y 56 B en IST1
  con el marco de #PF. El retorno de dibujo usa la pila supervisora.
  No existe retorno del ultimo fallo al cliente.

### Evidencia y semaforos

**Verde en QEMU** cuando [diagnostic.py](../../tools/boot/diagnostic.py) verifica la
base, ensambla dos veces, compara dependencias y contrato de bytes, rechaza
mutaciones de codigo, datos, cliente y destino, y observa ocho bloques,
`KP`, #PF 5, CR2 en la base del kernel, marco IST1, 16 respuestas y HLT.
El control altera el identificador HHDM en otra copia y exige `K!`, una
marca y CR3 original. En otra copia se sustituyen 19 instrucciones OUT
de PIC y PIT por UD2. El banco exige las mismas marcas, respuestas,
captura y fallo de usuario. Esto prueba que el recorrido ensayado no
ejecuto esos sitios. Conservar ambos controles fuera del medio fisico.

**Amarillo** para tiempo y repeticion en hardware. Los seis intervalos
TSC van del inicio del dibujo 2 al del 8 e incluyen escrituras de pantalla.
No equivalen a ciclos de CPU ni a milisegundos. El reloj del anfitrion
incluye QEMU, OVMF, la consola virtual y el sondeo hasta observar HLT.
Los segundos de CPU pertenecen al proceso QEMU. Falta medir con sensores
para informar vatios o temperatura. Comparar solo perfiles equivalentes.

**Rojo** para entregar dispositivos reales con el mapa Q35. El siguiente
paso tras confirmar las marcas es identificar la plataforma en modo de
lectura y validar las rutas de reloj e interrupciones antes de activarlas.
El framebuffer prestado basta para esta prueba tanto con RTX como con AMD
si la entrega satisface el contrato. El controlador grafico vendra en CPL3.
