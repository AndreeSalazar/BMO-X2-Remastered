# Sonda Ryzen: MASTER 5 / 10 / 11

Perfil experimental separado. No instala, no cambia UEFI, no arranca
aplicaciones ni cierra Ring 0. Es un paso entre la [topologia](../CPU/RYZEN-METAL.md)
y una medicion real. La Sonda 05 permanece independiente.

```powershell
python -B -m tools master_timing
python -B -m tools master_timing --prepare
```

El primer comando ensambla dos veces y verifica el ELF, luego arranca
QEMU dos veces con 12 vCPU. Comprueba cada suma por LAPIC, el orden
de las rondas, los sellos TSC, el p50/p99 de la pantalla y el HLT
final. Los controles sin SMT y con suma alterada no deben dar FIN.
En QEMU se rotula SOLO CORRECCION: no comparar sus tiempos con metal.

El segundo solo fabrica `esp/` y un `manifest.json` al lado, dentro
de `build/host/master-timing-*`. El manifiesto identifica el ELF, el
cargador y la configuracion. Para una prueba fisica se usa un medio
aparte y el menu de arranque puntual. No usar la particion donde
vive la Sonda 05. No se modifica ninguna particion automaticamente.

## Lectura de pantalla (hex)

| Fila | Dato |
|---|---|
| BSP / ALTA | LAPIC del coordinador y mascara de los doce que respondieron |
| CPU / FUENTE | Firma del procesador; 0 es CPUID AMD nativo; 000B0000 es el origen QEMU |
| SMT / MUESTR | Hermano del BSP admitido (LAPIC 1) y muestras por modo (006C) |
| 5, 10, 11 P50 / P99 | Ticks del TSC del BSP entre inicio de despacho y fin de recoleccion/validacion |
| ESP 5, 10, 11 | Percentiles desde fin de publicar hasta fin de recoleccion/validacion; no son tiempo puro de espera |
| BLOQ / SUMA | 110 bloques y suma 396478720 por ronda |

Cada modo ejecuta la misma suma de 110 bloques de 256 enteros. Son
las seis permutaciones de 5/10/11, repetidas 18 veces: 324 rondas y
108 muestras por modo. Solo se usa el reloj del BSP. El perfil real
exige RDTSCP y TSC invariante; no calibra segundos ni frecuencia
efectiva y no toma tiempos de otros hilos.

El perfil acepta BSP 0, la firma 00A20F12 y seis pares SMT verificados.
La reserva durante rondas usa PAUSE, no HLT. El panel dice RESERVA
ACTIVA; HLT se verifica al final. El ensayo mide una carga sintetica
en un estado de reposo definido, no representa consumo o latencia
con audio/teclado. La siguiente comparacion es agregar un perfil de
reposo real con despertar comprobado y una carga representativa, sin
mezclar resultados de ambos perfiles.

Registro [QEMU](../../Reports/amd-master-timing.json): ELF 10176 B,
RX 2121 B y 56 KiB de datos. El registro y su espacio de
ordenamiento reutilizan el pie de la pila de arranque; no reservan
paginas adicionales. La huella coincide con el paquete preparado.


## Variante de reposo por buzon

```powershell
python -B -m tools master_timing --rest
python -B -m tools master_timing --rest --prepare
```

Conserva los 324 turnos y las mismas sumas de 5/10/11. Un AP solo es
candidato a esperar despues de aceptar una reserva; en cuanto el MASTER
le concede trabajo vuelve a ejecutar. Se lee CPUID 80000001h ECX bit 29
por AP. MONITORX/MWAITX solo se ejecutan en ese carril si se anuncia el
bit y no se detecta hipervisor. Si falta, PAUSE con presupuesto. El BSP
no duerme por esta variante.

El AP arma MONITORX sobre la linea exclusiva del buzon, relee estado y
generacion antes de MWAITX, y vuelve a leer tras el retorno. MWAITX
lleva temporizador de 8192 ticks, no es una orden de cambio de BIOS
ni prueba de un estado electrico concreto. Hay limites de iteraciones
separados del temporizador. Fuentes: [manual AMD64, CPUID](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/programmer-references/24594.pdf#page=115)
y [referencia de operandos del temporizador en Linux](https://github.com/torvalds/linux/blob/master/arch/x86/include/asm/mwait.h#L549-L605).

| Fila adicional | Lectura |
|---|---|
| NATIVO / NAP | Mascara de AP que admitieron la instruccion y entradas a MWAITX; no prueba de ahorro energetico |
| RACE / VACIO | Orden observada entre armar y esperar, y retornos donde aun no habia orden nueva |
| PAUSE / MOD | Rondas de reserva que usaron respaldo y mascara del modelo artificial |

QEMU no ejecuta la instruccion nativa. Ademas del respaldo, el banco
ensambla un modelo aparte que fuerza exactamente un retorno sin orden
y una publicacion durante el armado del APIC 1. La relectura impide
saltar un turno. Ese ELF de modelo no entra en `--prepare --rest`.

Windows anuncio MONITORX en los 12 hilos del equipo de referencia,
con bit hipervisor activo. Eso no acredita que la variante haya usado
la instruccion en BMO arrancado directamente ni que mejore el p99.
Para decidir, comparar ambos ELF en arranques en frio y con el mismo
trabajo, sin sustituir el medio de la Sonda 05.


## Comparar las seis fotos de metal

```powershell
python -B -m tools master_compare init --setup "5600X / misma BIOS y RAM"
python -B -m tools master_compare media E:\
python -B -m tools master_compare add <sesion> --media E:\ --photo <foto.jpg>
python -B -m tools master_compare compare <sesion>
```

`init` imprime la carpeta de sesion bajo `build/host`. Sustituye
`<sesion>` por esa ruta, `E:\` por el medio de prueba y `<foto.jpg>`
por tu foto real. No apuntar a la unidad que contiene la Sonda 05.
No hay escritura en el medio. Los primeros archivos que verificamos
son el cargador EFI, la configuracion y el ELF, no el nombre del USB.

El orden de las tres parejas es **PAUSE/REPOSO, REPOSO/PAUSE,
PAUSE/REPOSO**. Cada foto debe venir de un arranque en frio, con el
mismo hardware, BIOS, RAM y ajustes. Guardar una foto completa del
panel `FIN` por arranque. Ejecuta `add` tras cada prueba o cuando
puedas presentar el medio correspondiente. La herramienta pide
transcribir el titulo, el pie y las parejas hexadecimales; no hace OCR.
Copia la foto a la sesion y coteja su huella en cada lectura.

Se rechaza el titulo QEMU, la fuente `000B0000`, el ELF de modelo,
los recuentos incoherentes, fotos duplicadas y una tanda REPOSO sin
entradas nativas, con mascara distinta de `FFE` o con PAUSE/MOD.
Los datos siguen siendo una **atestacion del operador**: una foto
no prueba por si sola la procedencia fisica ni el ELF en ejecucion.

`compare` solo publica `comparison.json` con las seis pruebas. Por
modo resume la mediana de los p50/p99 **de cada arranque** y su
rango, no un percentil global. Si los rangos de p99 se solapan,
dice **sin separacion**, aunque la mediana baje. Son ticks TSC de
la carga sintetica, no FPS, latencia de entrada ni energia.


## Ultima comprobacion antes de la placa

```powershell
python -B -m tools master_preflight --spin <esp-PAUSE> --rest <esp-REPOSO>
```

El verificador coteja los tres archivos con `master_compare`, copia
sus bytes a otro directorio y arranca esas copias con QEMU. Vuelve a
leer origen y copia al terminar. No sustituye el ELF con el del
reenlace: ese reenlace solo coteja la huella y obtiene simbolos para
verificar la memoria. Comprueba el titulo QEMU, el pie FIN y la leyenda
que distingue ambos modos. Su informe no se puede usar como metal.

### Primer par en metal, solo cuando decidas hacerlo

1. Usa un medio FAT32 aparte y sin datos que reemplazar. No uses el
   volumen de la Sonda 05. Para la primera prueba, copia **el contenido**
   de `esp` de PAUSE a la raiz: quedan `EFI` y `limine.conf`. Deja
   conectado un solo medio de prueba. Antes de reiniciar, `master_compare
   media X:\` debe informar PAUSE (sustituye `X:` por la letra del USB).
2. Apaga por completo y elige ese medio en el menu de arranque puntual
   del firmware; no cambies el orden permanente, BIOS ni Secure Boot.
   Cuando termine, fotografia la pantalla completa, incluido `FIN`.
   Si no aparece FIN, conserva la foto o el mensaje: no lo cuentes.
3. Repite en frio con el contenido `esp` de REPOSO y verifica que el
   comparador diga REPOSO. La leyenda debe decir REPOSO ACOTADO. En
   `NATIVO / NAP` esperamos mascara `FFE` y un contador mayor que cero;
   en `PAUSE / MOD` esperamos `0 / 0` para comparar reposo puro.

El primer par verifica el procedimiento. Para comparar p99 hacen
falta tres arranques por variante en el orden del comparador.

La [ultima pasada QEMU](../../Reports/amd-master-preflight.json) conserva
las huellas de las dos carpetas EFI y los recibos de pantalla.


## Un medio con menu manual para ambos modos

```powershell
python -B -m tools master_menu --spin <esp-PAUSE> --rest <esp-REPOSO>
```

Genera otra carpeta `esp/` bajo `build/host/master-menu-*`, con el
mismo cargador y los dos ELF verificados. El menu no arranca solo:
elegir **1 - PAUSE - referencia** o **2 - REPOSO - por buzon** con
las flechas y Enter. El banco espera sin pulsar nada y luego arranca
cada opcion en una VM nueva, cotejando su leyenda y el panel final.
El selector sigue [la configuracion de Limine](https://github.com/limine-bootloader/limine/blob/v12.x/CONFIG.md).

Cuando decidas ir a metal, copia una sola vez el contenido de ese
`esp/` a un medio de prueba aparte. `master_compare media X:\` debe
identificar **MENU PAUSE / REPOSO** y las dos huellas. Usa el menu de
arranque puntual del firmware. En el siguiente arranque en frio,
elige la otra opcion sin recambiar archivos en el USB. Las carpetas
individuales siguen siendo validas como plan alternativo.

Al registrar fotos con este medio doble, `master_compare add` pide
tambien la linea **RESERVA ACTIVA / SIN IRQ** o **REPOSO ACOTADO / SIN IRQ**.
Se comprueba contra el orden de la sesion: elegir la otra entrada no
se cuenta como captura correcta. No se escribe en ninguna unidad
fisica ni se altera UEFI desde la herramienta.

El [informe del selector QEMU](../../Reports/amd-master-menu.json) guarda
las dos selecciones y las huellas. El verificador tambien rechaza
un limine.conf con prioridad o un startup.nsh ajeno en el mismo medio.
