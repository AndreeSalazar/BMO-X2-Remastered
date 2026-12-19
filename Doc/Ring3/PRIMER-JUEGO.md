# Primer juego por CPU en Ring 3

El [motor DoomGeneric](https://github.com/ozkl/doomgeneric) y los datos de
[Freedoom](https://freedoom.github.io/) ya tienen una prueba de referencia
en Windows x64. El banco QEMU de este documento ya ejecuta el motor
en CPL3 y captura MAP01 desde su memoria, sin teclado real. El codigo
y los datos externos quedan en `build/host`, sin distribuirlos en este arbol.

## Referencia reproducible en Windows

Desde la raiz, con Visual Studio 2022 y su carga de trabajo C++:

```powershell
python -B -m tools doom_host
python -B -m tools doom_host --memory-wad
python -B -m tools doom_host --play
```

Sin `--play`, el banco envia pulsacion y liberacion de avance y giro,
verifica que el jugador se desplazo y guarda un cuadro RGB y `report.json`.
El reloj de prueba es simulado: el conteo de cuadros no mide FPS. Con
`--play` se abre el port oficial con teclado real. No usa la GPU de BMO.

Preparar en `build/host/doomgeneric-lab` una copia de
[DoomGeneric](https://github.com/ozkl/doomgeneric/tree/e257a09527062bfb986b6e5e0780839b6cbd5b71)
en `upstream` y extraer la [publicacion de Freedoom 0.13.0](https://github.com/freedoom/freedoom/releases/tag/v0.13.0)
en `freedoom-0.13.0`. El archivo esperado es
`freedoom-0.13.0/freedoom-0.13.0/freedoom2.wad`, SHA-256
`a8772e088847032510d97ba2312406a6998f21cbab44d4ff10696faa9c0ecd4b`.
Conservar los avisos de licencia de ambos proyectos. El comando rechaza
otro commit, cambios en el upstream y un IWAD distinto.

## IWAD prestado en RAM

`--memory-wad` carga el IWAD una vez en un bufer acotado de anfitrion
y cierra el archivo antes de llamar a `doomgeneric_Create`. El proveedor
esperado por DoomGeneric solo lee ese prestamo. `wad_span.c` valida la
cabecera y la extension del directorio y acota cada copia al final del
archivo, sin abrir archivos ni usar un asignador. La variante rechaza
otros archivos WAD y no devuelve un alias escribible al motor.

La partida Freedoom de referencia hizo 2693 lecturas del prestamo y
consumo 15366675 bytes. Los 110 tics, 152 cuadros y el RGB final coincidieron
con el proveedor stdio. Los controles cubren fin de archivo, desplazamiento
extremo, directorio fuera de rango y firma equivocada.

Esto prueba el proveedor en Windows. La sonda separada de Ring 3
descrita abajo ya usa una vista R/NX del IWAD. No comparte la copia
inicial ni el proveedor de Windows.

## Primer cuadro presentado dentro de BMO-X2_R

```powershell
python -B -m tools doom_host --memory-wad
python -B -m tools doom_preview
python -B -m tools doom_preview --show
```

El motor de Windows genera un cuadro real de Freedoom. La app Rust de
prueba conserva una muestra de 40 por 25 y 16 colores en una pagina
prestada. El compositor corrige la proporcion original de Doom a 4:3
y cubre los 800 por 600 pixeles del invitado sin recortar ni mostrar el
escritorio. No cambia el modo de video.

Con QEMU enfocado, **Super + 1** (fila superior del teclado; Super es la
tecla Windows) abre el cuadro en el primer espacio. **Esc** o **F6**
retiran su superficie y devuelven el escritorio. Si Windows intercepta
Super, F4 abre el cuadro desde el primer espacio. Super y el teclado
numerico conservan el cambio de espacio; F5 abre Barras en los demas.
El banco comprueba los 480000 pixeles, el cambio de foco, ambos
modificadores Super y la retirada sin borrar el espacio vecino.

El ELF normal de escritorio conserva su huella. Para la variante se
regenera el mapa de retornos del cliente y se exige el mismo codigo de
Ring 0 salvo el operando verificado del limite RX. No hay syscall nueva,
GPU ni WAD instalado en el invitado. El codigo del motor sigue en Windows:
lo que se prueba dentro de BMO es el camino del cuadro, su aislamiento
y la revocacion. La captura PNG queda bajo `build/host/doom-preview-*`.

## Referencia a color completo en QEMU

`python -B -m tools doom_color --show` arranca un banco independiente
de presentacion. El cliente CPL3 toma la salida original de DoomGeneric
(640 por 400 RGB) y la escala por vecino mas cercano a 800 por 600.
No reduce la resolucion de entrada ni aplica su propia paleta. Sin
`--show`, el banco coteja toda la pantalla con el oraculo RGB, verifica
el retiro de las paginas y rechaza una semilla invalida sin publicar.

Este banco no sustituye el escritorio de Super + 1. Reutiliza los turnos
del perfil `desktop_display` con los mismos bytes del supervisor y
pone la semilla en el cuadro privado RW/NX de la prueba. Escala en el
mismo bufer, de atras hacia delante, sin agregar otro cuadro ni una
llamada al kernel. Esta semilla es una imagen, no un IWAD protegido.
No hay partidas ni entrada interactiva en este banco.

`python -B -m tools doom_abi` recompila el motor y el lector acotado de
WAD sin el adaptador Win32 ni el lector stdio original. Es un inventario
COFF x64 de objetos, no un enlace invitado. El informe separa los seis
callbacks del motor (pantalla, entrada y tiempo, entre otros) y las
referencias a biblioteca C que quedan por reemplazar en Ring 3.
Ningun objeto COFF se carga en BMO.

## MAP01 dibujado desde el IWAD en Ring 3

`python -B -m tools doom_iwad` arranca un perfil Q35 de prueba y
entrega el IWAD fijado de Freedoom al cliente Rust. El cliente valida
la cabecera, los limites de sus 3610 entradas y las referencias de
las lineas de MAP01. Lee 1189 vertices y dibuja 1274 segmentos en
planta, sin imagen previa ni motor de Windows. El host solo verifica
el resultado RGB y conserva el PNG bajo `build/host/doom-iwad-*`.

El perfil optativo de presentacion usa 256 MiB en QEMU para el arranque
de Limine con el ELF grande. No es un minimo de BMO ni consumo medido.
El activo tiene 28787748 B; 14 tablas de 4 KiB lo separan como R/NX.
No se permite ejecutar o escribir el activo, no se entrega a DMA y
su rama se retira tras exito o rechazo. El banco lee las tablas
durante el prestamo y comprueba su retirada. Rechaza directorio y
entrada fuera de rango y un indice de vertice invalido sin publicar.
No modifica las imagenes normales, no instala el IWAD en medios de
arranque y no agrega llamadas. Este es un mapa estatico, no una partida.

### El lector C en el mismo mapa

Con `clang.exe` junto a las otras herramientas LLVM (o indicar su ruta
con `BMO_CLANG`), ejecutar `python -B -m tools doom_iwad --c-reader`.
Compila `wad_span.c`, el lector de memoria empleado por DoomGeneric,
como objeto ELF x86-64 sin CRT de Windows. La app Rust invoca su ABI C
en Ring 3 y coteja los mismos 480000 pixeles y los tres rechazos.
Prueba EOF, un pedido parcialmente fuera del archivo y un offset
extremo. El WAD conserva su vista R/NX; el perfil NASM no cambia.
Se ejecuta el lector C, no el motor completo.

### Objetos ELF del motor (previo al cargador)

Guardar [musl-1.2.5.tar.gz](https://musl.libc.org/releases/musl-1.2.5.tar.gz)
en `build/host/doom-toolchain` y ejecutar `python -B -m tools doom_elf`.
El banco verifica la huella del archivo y solo extrae declaraciones C:
no enlaza ni ejecuta musl o Linux. Compila el motor fijado sin el
adaptador Xlib ni el lector stdio original; agrega el lector de RAM.
Los errores pasan por stderr: se excluye el lanzador Zenity y se
rechaza cualquier referencia a una shell. No se modifica el upstream.
`doomcore.o` es ELF64 relocatable SysV, no un ejecutable. El informe
`abi.json` enumera los simbolos que todavia exige. Los callbacks
`DG_*` y la salida C deben resolverse en Ring 3 antes del enlace
final. Ya incorpora el asignador; el futuro cargador tiene que
conceder su arena e inicializarlo antes de llamar al motor. No hay
partida del motor completo en el invitado todavia.

### Memoria C acotada en Ring 3

`python -B -m tools doom_heap` ejecuta `malloc`, `calloc`, `realloc`
y `free` en la sonda display de BMO. El asignador de un solo proceso
tiene 128 reservas simultaneas, metadatos separados del area de
datos y una cuota de bytes entregada al arranque. No obtiene paginas
por si mismo ni debe compartirse entre trabajadores. `doom_elf`
enlaza estos cuatro simbolos al objeto del motor, no al supervisor.

El caso positivo usa 1 MiB privado dentro del cuadro de prueba. Verifica
alineacion, recuperacion de huecos, ceros de calloc, aritmetica bajo
limites, rechazo de punteros interiores y de dobles devoluciones, y
conservacion de datos cuando realloc falla. Con 256 B la misma peticion
grande se rechaza y no se publica un cuadro. En ambos casos se retira y
limpia la memoria de la sonda. No se modifica el supervisor RX.
Este MiB es un presupuesto del banco, no una medida del heap que requiere
una partida de Doom.

### Operaciones C sin servicios del sistema

`python -B -m tools doom_heap --libc` verifica en CPL3 el subconjunto
de memoria, cadenas y enteros: copias exactas, solapamiento en
`memmove`, comparaciones ASCII, busqueda, duplicacion con falta de
memoria y conversion decimal. `atoi` satura fuera del rango de
`int` en esta biblioteca de proposito acotado; no es la politica
de todas las bibliotecas C. Se mantienen las fronteras RX para
codigo, R/NX para constantes y RW/NX para la reserva. No se enlaza
la libc de Windows ni musl: las cabeceras externas solo sirven para
las declaraciones del motor. `doom_elf` excluye estos simbolos de
su lista de pendientes y no permite invocar una shell.

### Apertura C del WAD, sin acceso general a archivos

`python -B -m tools doom_iwad --stdio` ejecuta `fopen`, `fread`,
`fseek`, `ftell` y `fclose` dentro del invitado. El adaptador acepta
solo el nombre prestado en modo `r` o `rb`, mantiene un cursor de
uso exclusivo y da errores por ruta distinta, escritura, doble
apertura o posicion fuera del activo. Una lectura parcial devuelve
solo los objetos completos que llegaron y deja intacto lo demas.

El banco confirma que el invitado obtiene el mismo MAP01 y rechaza
los tres archivos invalidos sin publicar. La sonda prueba tambien
un cursor cerrado, EOF, desbordamiento de conteo y offsets extremos.
Las paginas del IWAD siguen siendo R/NX y Ring 0 no cambia.
`doom_elf` enlaza el adaptador C con el objeto del motor. El cargador
futuro debe entregar el mismo IWAD al selector del motor y a stdio.
No hay acceso al disco ni almacenamiento de configuracion o partidas.
### Diagnostico sin disco (QEMU)

`python -B -m tools doom_heap --diag` ejecuta en CPL3 nueve rutinas de
salida y formato, incluidos los argumentos variables del ABI ELF SysV.
`stdout` y `stderr` comparten un registro privado en RAM, no un archivo.
El proceso liga un buffer de hasta 16 KiB. Una escritura que no cabe se
rechaza completa; `fwrite` no reconoce handles de archivos. El banco usa
24 bytes y verifica una secuencia exacta de 18, overflow, formato no
admitido, handle ajeno y falta de espacio sin tocar el centinela. Verifica
tambien la huella RGB y la limpieza de la concesion al retirarse.

El formateador admite enteros, hex, punteros, cadenas y caracteres, con
ancho y precision acotados. No admite flotantes, argumentos de ancho
dinamico ni `%n`. `snprintf` limita el resultado logico a 4096 bytes y
termina el prefijo cuando hay truncamiento normal. Cada mensaje al registro
tiene hasta 511 bytes; uno mas largo se rechaza sin publicarlo. El banco
C usa 3941 bytes RX, 928 bytes de pila comprobada y una sola puerta
terminal ya existente; no agrega permisos ni modifica Ring 0.

`doom_elf` baja de 24 a 13 importaciones pendientes. En ese punto faltaban los seis
callbacks de DoomGeneric, decimales/lectura de configuracion y la ruta
explicita de salida y de operaciones no soportadas de archivos. Nada de
esto ya inicia una partida ni publica cuadros del motor invitado.

### Adaptador DoomGeneric (QEMU, servicios de prueba)

`python -B -m tools doom_heap --port` ejecuta las seis funciones
`DG_*` en CPL3, con un proveedor de reloj, teclado y video del banco.
Prueba el retorno en 32 bits del reloj de 64 bits, una lectura anterior,
y una espera delegada; pulsacion y liberacion sin consumir al recibir
punteros nulos; y titulo ASCII acotado. El proveedor compara los 256000
pixeles de un cuadro XRGB de 640 por 400 y rechaza un ultimo pixel
incorrecto. Registra un cuadro consumido y tres descartes: sin buffer,
compositor ocupado y cuadro incorrecto. Solo publica el recibo del banco.

Cliente del banco: 1287 bytes RX y 208 bytes de pila verificada. Misma puerta
terminal y supervisor del perfil display; sin nuevas syscalls.
`doom_elf` enlazo los seis callbacks y dejo 11 simbolos en esa etapa:
cuatro del proveedor real de Ring 3 (leer reloj, ceder por plazo,
consumir tecla, entregar cuadro) y siete del runtime C. El proveedor de
prueba no entra en el ELF del motor. Sigue faltando enlazar/cargar el
motor como proceso invitado con heap, pila y estado de CPU propios.
No hay partida ni FPS medidos.

### Perfil inicial sin escritura

`python -B -m tools doom_runtime` prueba en el host las conversiones
acotadas del perfil, el error EROFS de mkdir/remove/rename y que exit
entrega el estado al callback de retirada. No finge exito al guardar.
El lector de enteros reemplaza las llamadas ascendentes a sscanf solo
en las copias de construccion; no hay un scanf de proposito general.
Las conversiones flotantes se compilan con el ABI de punto flotante
del motor; el banco host no prueba el contexto SSE del invitado.

Antes de incorporar raton, `doom_elf` dejaba cinco importaciones. Ahora
son seis: reloj, espera, tecla, raton, presentacion y retirada. El informe distingue texto, constantes, datos
y BSS **sin alineacion de carga** y lee del motor la zona minima de
6 MiB. El banco de heap de 1 MiB no cubre esa zona, y la zona tampoco
incluye el framebuffer ni otras reservas del motor.

Antes de llamar a `doomgeneric_Create`, proveer los cinco servicios y
enlazar/cargar un ejecutable de Ring 3 con codigo RX, datos y pila
privados RW/NX, estado SSE y un heap con cupo para la zona y las otras
reservas. Prestar el WAD R/NX sin disco. El primer hito exige que el
motor genere su propio cuadro, procese entrada y salga sin detener el
escritorio. No exige partidas guardadas, audio ni GPU.

Ver [contratos reutilizables de Ring 3](CONTRATOS-REUTILIZABLES.md)
para las reglas y pruebas que se pueden aplicar a otras apps.

## Que pide Doom y quien lo atiende

`python -B -m tools doom_elf` guarda en `abi.json` cada simbolo pendiente
y, en `pending_contracts`, agrupa sus objetos solicitantes por contrato.
El banco falla si aparece una importacion sin clasificar. Este inventario
sale del ELF y sus objetos, no de ejecutar el motor. Una importacion
enlaza una funcion; no implica que cada partida tome esa ruta ni que
haga falta una syscall por funcion.

| Necesidad | Ejemplo | Estado y alcance |
| --- | --- | --- |
| Leer datos | `fopen`, `fread`, `fseek`, `ftell`, `fclose` | El proveedor del banco solo reconoce el IWAD prestado. Lee desde RAM; no traduce una ruta a un disco. |
| Memoria y diagnostico | `malloc`, `free`, `printf`, `fwrite` | Rutinas locales ya probadas. `fwrite` reconoce los canales de diagnostico; no escribe partidas. |
| Tiempo y espera | `bmo_doom_time_ms`, `bmo_doom_wait_ms` | Pendiente el servicio real. |
| Entrada y video | `bmo_doom_take_key`, `bmo_doom_present` | Pendientes foco y compositor real. La prueba A/B/C va primero. |
| Conversion y calculo C | `atof`, lector de enteros y `fabs` | Compilados y probados en host; no precisan permiso de dispositivo. |
| Salida del proceso | `exit` | Entrega el estado a la retirada; falta el proveedor real de BMO. |
| Directorios y guardados | `mkdir`, `remove`, `rename` | El perfil sin disco deniega los tres. El motor puede intentar crear directorios desde el arranque. |

El primer perfil debe ser **jugable sin persistencia**: prestar solo el
IWAD, cargar el motor con su heap y pila, verificar el primer cuadro y
movimiento, y salir limpiamente. Los intentos de escribir o crear
directorios sin permiso deben fallar con un resultado explicito; no
simular que se guardo una partida. Comprobar en la ejecucion que Doom
puede continuar con valores por defecto. En el siguiente perfil, probar
partidas en un espacio privado en RAM antes de usar un disco virtual.
El guardado actual de Doom borra el destino antes de renombrar su
temporal; no usar esa secuencia como evidencia de reemplazo seguro.
Adaptar el guardado a un reemplazo confirmado que preserve la version
anterior si el nuevo dato no llega a publicarse.

### Imagen ejecutable para el cargador

`python -B -m tools doom_launch` enlaza el motor completo como
ELF64 ET_EXEC sin importaciones pendientes del banco. Guarda
`doom.elf`, cargas de archivo separadas y `loader.json` con direccion,
paginas, permiso y longitud que se inicializa en cero por segmento.
El enlace se repite y los bytes deben coincidir. El punto de entrada
esta en RX; constantes R/NX; datos, BSS, 16 MiB de heap y 128 KiB de
pila RW/NX. Una pagina entre datos y pila queda sin mapear. Valida
los rechazos por W+X, segmento dinamico, entrada fuera del codigo,
solape, longitud de archivo incorrecta y pila sin guarda.

El cargador aun tiene que **aplicar** ese mapa, preparar SSE2 y poner
RSP en el tope de la pila. El contrato entrega la vista R/NX del IWAD
a 0x04000000 en RDI, y su longitud en RSI. El arranque liga el IWAD,
el heap y el registro, llama a `doomgeneric_Create` y tiene una
ruta acotada de ticks. El proveedor de prueba tiene reloj simulado,
reproduce eventos de teclado y raton y reserva una captura XRGB tras
la secuencia de avance y giro. Su salida termina con una marca de banco, no con la retirada
real de un proceso. El informe del enlace por si solo no mide memoria
en uso ni acredita la ejecucion.

## MAP01 generado por el motor invitado

`python -B -m tools doom_launch` imprime el directorio del ejecutable.
En QEMU ejecutar `python -B -m tools doom_guest <directorio>/doom.elf`.
El banco aislado Limine/NASM instala el mapa, habilita SSE2 y presta
el WAD verificado R/NX. El ejecutable entra en CPL3, termina
`doomgeneric_Create` y genera 150 cuadros con reloj de prueba. Se
ignora la transicion inicial de Create. El cuadro de MAP01 de
640 x 400 se extrae con QMP desde la RAM del invitado; no se inyecta
una imagen host ni se dibuja en VGA. Se repiten el arranque y la
huella RGB. Un control con puntero IWAD nulo sale en fase 1 sin
producir cuadro.

El verificador coteja 11574 hojas de usuario (programa, memoria y WAD),
sus ramas, guardas y ausencia de acceso de CPL3 en las hojas supervisoras.
Este ELF experimental tiene 791 bytes RX supervisor; reserva aparte
48 paginas de tablas para el cliente. La imagen normal y su ABI quedan
sin cambios. No hay entrada real, cambio de frente, FPS ni prueba en
metal. Las capturas PNG e informes no se agregan al repositorio.
El paso siguiente es conectar reloj y teclado reales, presentar cuadros
en el compositor persistente y comprobar avance y giro.

## Teclado, raton y perdida de foco

El [driver USB](ESCRITORIO-USB.md) existente publica eventos. El nuevo
adaptador de Doom vive en Ring 3: convierte pulsacion y liberacion HID
a codigos del motor, traduce desplazamiento relativo del raton y
conserva transiciones de botones dentro de una cola acotada. Las flechas
y WASD controlan movimiento, E o espacio permite usar, y el raton
entrega giro y botones. Super y los atajos siguen en el escritorio.
Doom no recibe el dispositivo ni un handle USB.

Cuando se pierde foco, se descartan las pulsaciones no entregadas,
se sueltan las teclas y botones que el motor ya vio y se borra el
movimiento pendiente. W y flecha arriba pueden compartir la misma
accion sin soltarla hasta que ambas queden arriba. Las colas tienen
limite; un desborde fuerza la liberacion ordenada en vez de dejar
una tecla pegada. `python -B -m tools doom_input_check` verifica
aliases, repeticion, desborde, limites de movimiento y clic rapido.

En QEMU, el banco de Doom inyecta palabras con el mismo formato USB
sin usar el dispositivo real. En MAP01, W mueve al jugador; al perder
foco se entrega su liberacion y la posicion se estabiliza tras la
inercia. Un movimiento de raton sin foco no cambia la vista. Al
recuperar foco, un delta horizontal cambia el angulo sin trasladar al
jugador. Se cotejan las posiciones, los angulos y el cuadro repetido
y se reciben dos flancos de teclado y un evento de raton.
### USB virtual hasta el adaptador, en un arranque separado

`python -B -m tools doom_usb_input` envia 19 eventos por QMP a los
dispositivos USB del Q35. El controlador xHCI y el IPC existentes
entregan las palabras a un lector de prueba en CPL3. F4 le da foco al
destino; Super se queda en el gestor y libera W, A y el boton izquierdo
en el mismo turno. Evento sin foco, vuelta al foco, giro con signo
negativo y nueva pulsacion se comprueban contra los recibos del lector.
La variante usa el adaptador C del motor. El driver queda identico y en
Ring 0 solo cambia el inmediato que delimita el nuevo lector del banco.

`python -B -m tools doom_usb_input --with-doom` guarda los recibos y pasa
palabras seleccionadas al arranque instrumentado del motor. Se cotejan
el avance, la parada tras soltar, el giro sin traslado y dos cuadros
finales identicos. La huella del primer reporte queda en la prueba del
motor. Son dos perfiles QEMU: USB y adaptador en el primero, motor y
reproduccion en el segundo. Aun no hay una partida interactiva, reloj
real ni prueba de desconexion en el motor. El banco de la siguiente seccion une motor y USB sin reproduccion; el
compositor persistente todavia va por separado.

### Doom y USB en el mismo arranque Q35

`python -B -m tools doom_usb_live` arma el ELF con Freedoom y lanza una
variante experimental. El motor reemplaza al lector del banco, no al
driver. El xHCI conserva su dominio DMA; Doom tiene sus propias tablas,
sin MMIO, y usa la puerta existente para recibir un mensaje de entrada.
El mapa de Doom no existe en la PD activa del driver. Se cotejan las
hojas RX, R/NX, RW/NX, la guarda ausente y el balance de los mensajes.

El banco inyecta HID por QMP en el xHCI virtual mientras MAP01 ya corre:
F4 enfoca, W avanza, Super libera W, el raton sin foco no altera la vista
y F4 restablece el foco. Un delta horizontal gira sin mover al jugador.
Se guardan cuadros de inicio y final extraidos de RAM con QMP, no de
VGA. El reloj del motor es simulado aunque WAIT cede al driver en cada
vuelta. No prueba FPS reales, recuperacion completa ni el escritorio
normal. El ELF no se instala. No se agregaron syscalls.

### Primera partida visible en la ventana Q35

`python -B -m tools doom_usb_live --show` abre la variante de juego en
QEMU. La entrada se activa al estar listos el USB y el primer cuadro.
`INPUT ON/OFF` indica el foco del juego. F5 o Super lo sueltan y F4
lo recupera. WASD o flechas mueven al jugador; el raton gira la vista.
`--autofocus` verifica el arranque de la ventana: la primera tecla W
mueve al jugador sin F4; F5 suelta W aun presionada y cambia el indicador. La ventana ya no corta tras 4096 iteraciones; cerrar QEMU termina la partida.
No se instala nada ni se modifica la imagen del escritorio normal.

La imagen 640x400 se escala por vecino mas cercano a 800x500, centrada
en 800x600 con bandas negras. Ring 3 prepara una fila y usa el INVOKE
de pantalla ya existente. El framebuffer VGA RW/NX sigue siendo
exclusivo del supervisor: ni Doom ni el driver xHCI mapean VGA.
El recibo se publica tras enviar las filas necesarias y la fila final
599. No hay flip atomico. El juego solo usa el reloj monotonico con
`--clock`.

`python -B -m tools doom_usb_live --video` coteja los 480000 pixeles de
cada captura VGA con un oraculo independiente derivado del cuadro
completo producido por Doom. El mismo arranque verifica teclado,
perdida de foco y giro. Se rechazan un token incorrecto, la fila 600
y el uso de pantalla con el selector de WAIT antes del primer cuadro.

### Reloj monotonico del motor en Q35

`python -B -m tools doom_usb_live --clock --hud` verifica el motor
con HPET. Agregar `--show` abre la ventana; quitar `--hud` deja el
reloj activo sin panel. Sin `--clock` se conserva el banco anterior
con tiempo simulado.

El lector consulta el reloj con selector 2 de WAIT, su handle RX
actual y payload cero. La consulta no toma un mensaje USB ni espera
un cuadro. La puerta rechaza el token ajeno y el payload no nulo.
HPET no esta mapeado en Ring 3: el supervisor entrega ticks de 10 ns
y el adaptador los convierte a milisegundos desde el arranque local.
La espera del motor conserva su plazo aunque USB lo despierte antes.

El banco exige avance de al menos 40 ms antes de dibujar, y mide el
contador real `gametic` en dos ventanas de al menos un segundo:
reposo y rafaga USB con el juego sin foco. Exige al menos 20 informes
recibidos en la rafaga y coteja el ritmo esperado de 35 tics por
segundo. Esto no equivale a 35 FPS: el recibo VGA de MangoHud mide
otra cosa. La prueba no usa teclado fisico ni instala el perfil.

### Menos copias VGA, sin ampliar Ring 0

El banco usa el cuadro anterior ya confirmado. Compara cada fila
fuente de 640 pixeles una vez, antes de decidir si hay que enviar sus
filas escaladas. La primera imagen y cada cambio de permiso pintan las
600 filas. El HUD conserva su cadencia, el indicador de foco se actualiza
al cambiar de estado y la fila 599 se envia aun si no cambia para no
perder el recibo de HPET. No se usa un hash para decidir igualdad.

`python -B -m tools doom_usb_live --autofocus --clock --hud` compara
la salida visible con el cuadro del motor. El reporte cuenta las filas
por imagen y las omitidas. Agregar `--full-rows` ejecuta la referencia
de 600 filas por cuadro, con el mismo guion de entrada y verificador.
Los FPS/p95 de estas pruebas no son una comparacion de metal ni una
medicion de MASTER. La optimizacion presume un unico escritor VGA.

El perfil probado sigue siendo Q35 experimental y no instalable.
Arrancar el perfil normal en Ryzen no aplica estos cambios ni abre
Doom. Un futuro perfil fisico necesita confirmar por separado el
framebuffer de UEFI, el controlador USB real, el reloj, y las rutas
PCI/IOMMU e IRQ. Esta prueba no modifica el medio de arranque.

### Dos superficies y recibos de presentacion en Q35

`python -B -m tools doom_usb_live --autofocus --clock --hud --compositor`
ejecuta Doom y un panel de prueba con estado separado en el mismo
cliente de Ring 3. Cambiar `--autofocus` por `--show` abre la ventana:
F6 mueve el panel, F7 retira la superficie de Doom, F8 la vuelve a
publicar. F7 no termina el motor ni cierra un proceso.

El contrato de dos ranuras separa escritura, envio y recibo. Mientras
hay un cuadro pendiente no se concede la otra ranura a un productor.
La ranura anterior solo queda libre cuando el compositor confirma la
nueva. Un rechazo o cancelacion no reemplaza el frente. Al retirar se
renueva la generacion, y el siguiente recibo de la anterior se rechaza.
`python -B -m tools surface_pair_check` prueba estas transiciones.

Al mover el panel se reutiliza el frente de Doom y se repintan las
filas de la union de las dos posiciones. Las capturas cotejan tambien
la zona que el panel destapa. El HUD usa la marca HPET publicada
despues de confirmar el cuadro. El umbral inicial de repintado completo
es 300 de 400 filas fuente cambiadas; es una regla del banco, no un
umbral ganador medido en Ryzen. `--full-rows` mantiene la referencia
de 600 filas. El reporte separa tiempo CPU del proceso QEMU, tics del
motor y tiempos de presentacion. La demora de W se observa por QMP;
incluye el sondeo del anfitrion y no mide latencia fisica. Los dos
buferes de Doom ocupan 2000 KiB en total. No hay flip atomico de VGA.

El contrato es cooperativo en esta prueba; ambos productores siguen
en el mismo espacio de direcciones. Estas pruebas no demuestran
aislamiento entre procesos ni sustituyen el escritorio persistente.
El paso siguiente es mover los prestamos y el compositor a clientes
aislados, y probar la caida real de Doom sin perder la app vecina.

### Ruta despues de la primera partida visible

1. **Servicio de juego.** Extraer el foco del proveedor experimental y
   dar a la app un canal del gestor separado del lector USB. Exigir
   prueba simultanea: el teclado va solo a la app enfocada y una
   segunda app mantiene su estado mientras Doom corre.
2. **Video del compositor normal.** Sustituir la copia por filas
   del banco por una superficie prestada, con numero de cuadro y
   recibo antes de reusar el buffer. Verificar la vuelta al escritorio
   con Super mientras otra app conserva su estado.
3. **Reloj y carga.** Llevar el reloj y el plazo del banco a la app
   del escritorio persistente. Medir tiempo de cuadro y latencia
   desde HID hasta presentacion, no contar tics del motor como FPS.
4. **Fallos y ciclo de vida.** Desconectar y reconectar teclado y mouse
   con entradas presionadas. Cerrar Doom durante un prestamo de video,
   volverlo a abrir y rechazar el handle viejo. La primera prueba debe
   comprobar que no quedan movimientos ni teclas pegadas.
5. **Juego completo.** Validar menus, disparo, cambio de mapa y muerte;
   despues audio y guardados acotados. IWAD de solo lectura, partidas
   guardadas en un destino separado. Salir no debe reiniciar el USB.
6. **MASTER despues de medir.** Mantener serial la simulacion como base.
   Comparar conversion/composicion por bandas en uno y varios nucleos
   para el mismo recorrido. Medir p95/p99, espera del coordinador y
   RAM; si SMT empeora la latencia, no usarlo para ese trabajo.
7. **Hardware y cierre.** Repetir la matriz en Ryzen solo despues de
   pasar QEMU. Separar los resultados de juego de las pruebas de
   aislamiento PCI, IOMMU, DMA e IRQ fisica para cierre de Ring 0.

## Orden para QEMU

1. **Superficie persistente.** El [escritorio](ESCRITORIO-QEMU.md)
   termina en HLT. Primero aceptar sucesivos cuadros desde un cliente
   con cuota, confirmacion, cancelacion y recuperacion. Empezar con
   patrones de prueba y comparar los pixeles fuera del invitado.
2. **Entrada y foco.** Entregar pulsaciones y liberaciones del
   [gestor](../Arquitectura/UNIFICADO.md) por IPC. Al cambiar de espacio
   con Super y teclado numerico consumir el atajo en el escritorio,
   liberar teclas del juego y recuperar foco sin teclas atascadas.
   Probar tambien desconexion. Entrada USB y escritorio siguen separados.
3. **Tiempo.** Exponer un reloj monotono al proceso y una espera con
   plazo. Un pulso de dispositivo no representa el tiempo del juego.
   No sondear en bucle ni bloquear al compositor al pausar.
4. **Carga nativa.** Medir un motor C freestanding y su adaptador Rust,
   pila, heap acotado, biblioteca C e importaciones reales. Resolver
   lectura y posicion en un IWAD de solo lectura en RAM. Ningun acceso
   directo a disco, IRQ, BAR ni DMA desde el juego.
5. **Primera partida.** El contrato de [DoomGeneric](https://github.com/ozkl/doomgeneric)
   sirve de referencia para inicializar, entregar cuadros, leer teclas,
   consultar milisegundos y dormir. Arrancar con teclado y dibujo por CPU.
   Dejar sonido, guardado y aceleracion para perfiles posteriores.

Un ejemplo de presupuesto es un cuadro XRGB de 320 por 200, 256000 B
sin alineacion. Dos cuadros separados a paginas de 4096 B ocupan
126 paginas (504 KiB). Esta cuenta no incluye contenido, motor ni
escalado. Medir antes de reservar. No ampliar Ring 0 para financiarlo.

Aceptar la prueba al entrar en una partida, moverse, pausar, cambiar de
espacio, volver y salir sin perder el escritorio ni conservar concesiones.
Medir tiempo de cuadro, latencia de entrada y memoria maxima en QEMU.
Ningun resultado de este juego concede permisos fisicos ni congela la ABI.

## Que orquesta MASTER

No dividir la simulacion de Doom ni sus estructuras compartidas sin
aislar trabajo independiente. El primer hito es un ejecutor para el
motor y operaciones separadas de conversion y composicion de cuadro.
Colas de trabajos, prioridad y descarte pertenecen a Ring 3. El lector
entrega eventos de teclado/foco; el juego no toca USB. El IWAD se sirve
como datos de solo lectura mediante un recurso acotado, no como acceso
directo al disco. El adaptador necesita un reloj monotono y una espera
con plazo autenticados por el contrato de servicios.

Solo una vez verificados pixeles y avance del juego, comparar lotes
identicos por regiones independientes con 5/10/11 trabajadores. Medir
tiempo de cuadro, latencia p95 y espera del coordinador. Ocupar todos
los hilos no es un criterio de exito si el cuadro no llega antes.
