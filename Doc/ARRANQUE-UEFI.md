# Despertar UEFI y primera frontera CPL3

Estado `qemu`. EDK2 inicia Limine 12.11.3 con revision base 3 del
[protocolo](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md).
El BSP usa la pila propia, dibuja 48 x 24 pixeles turquesa y retira el
mapa de Limine. La [memoria](../kernel/memory/CONTRACT.md) y la
[puerta de usuario](../kernel/abi/CONTRACT.md) tienen perfiles fijos.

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
[excepcion de B](../tools/fault_contract.py) usan 1 y cambian una
secuencia conocida desde 0x400210. Solo #SS prepara ademas un descriptor
de datos no presente en la copia de la GDT de esa variante. El valor 3 corresponde
al [perfil USB](USB-Q35.md) separado que ejecuta el checkpoint. La pila B
cambia de propietario antes del arranque de ese perfil.
[Informe](../Reports/ring0-entry.json) y [captura](../Reports/ring0-entry.png).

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
python -B tools/wake.py --efi build/limine/limine-binary/BOOTX64.EFI
```

La corrida imprime su directorio en `build/host`. Ahi deja `entry.elf`,
`boot.json`, los registros y las capturas de cada caso.

### Repeticion con WHPX

El modo `--whpx` del checkpoint agrega siete arranques sin USB con
aceleracion de hardware en Windows. Requiere WHPX disponible. El banco
coteja los ELF, la cadena de arranque, el vector real y las respuestas
de A. Ver [criterios por vector](../kernel/fault/CONTRACT.md).
La prueba adicional permanece en estado QEMU. Sin esa opcion se puede
repetir TCG por separado omitiendo `--record` para preservar el informe.

## Diagnostico independiente

Tras completar `python -B tools/checkpoint.py --whpx --record`, usar el
directorio de la primera corrida que imprime el banco. Sustituir el
nombre de ejemplo por el real.

```powershell
python -B tools/diagnostic.py build/host/uefi-XXXXXXXX --record
```

El [ensayo](../tools/diagnostic.py) vuelve a verificar el ELF normal,
sus dependencias, el segundo enlace y la huella de Limine. Crea una
carpeta temporal independiente y prueba en QEMU la seleccion de
`\EFI\BMO-X2\BOOTX64.EFI` mediante la consola de OVMF. El archivo
`startup.nsh` es exclusivo del banco virtual. El ensayo no escribe
en particiones fisicas ni modifica las variables del firmware real.

La unidad de distribucion son solo los tres archivos del directorio
`EFI/BMO-X2` publicado por el ensayo. Verificar sus SHA-256 contra
[el informe](../Reports/diagnostic.json) tras copiarlos. No mezclar
perfiles ni sustituir otros cargadores. El [menu local](../kernel/boot/diagnostic.conf)
espera tres segundos y selecciona el ELF normal sin concesion DMA.
Se espera la marca turquesa y una parada deliberada. El diagnostico
no instala un sistema en disco y no tiene interfaz para salir.

Una particion FAT32 de datos puede no aparecer en el selector de
archivos del firmware. Conservar el tipo de particion, orden de arranque
y politica de firmas existentes. Si el firmware no la ofrece o rechaza
el cargador, queda pendiente la prueba fisica. No contar como metal
una copia de archivos, una comparacion de huellas ni un arranque de QEMU.
