# Cabina: grabadora y tablero separados

El tablero de Cabina vive en Rust no_std y observa solo datos que su
proveedor tiene autoridad para entregar. La vista previa Q35 cuenta
cambios de panel, espacio y puntero. Tambien muestra el retorno real
`INVOKE -2` del control de generacion al iniciar la sesion USB, tras
una solicitud de prueba con un handle de otra generacion. Si no vuelve
`-2`, la prueba falla en vez de inventar el evento. El resultado del
control no es un registro continuo de Ring 0 ni concede acceso a sus
datos. No conserva teclas ni muestra audio o GPU.

## Frontera de Ring 0

No se agrega una puerta ni una tabla al kernel en este corte. Si un
banco identifica un hecho privilegiado que Ring 3 hoy no puede ver,
probar un productor minimo en un perfil separado antes de integrarlo.

- Ring 0 anota el hecho en el origen: secuencia, reloj/unidad, tipo,
  objeto acotado, generacion y motivo enumerado. Sin punteros ni datos
  del usuario. Anillos acotados por CPU cuando haya mas de un emisor.
- Publicar primero el cuerpo, luego la secuencia confirmada. No
  bloquear ni esperar al visor. Contar saltos, sobrescrituras y
  descartes por reentrada; una vista sin fuente no equivale a cero.
- Exponer solo una copia o prestamo R/NX revocable al servicio de
  Cabina. Ring 3 filtra y correlaciona; no modifica registros, no
  recibe un mapa arbitrario y no adquiere autoridad de control.
- No prometer persistencia tras reinicio ni orden global entre CPUs
  antes de probarlos. Distinguir una razon observada de una deduccion.

## Reproducir la vista previa

```powershell
python -B -m tools cabina_bench
python -B -m tools cabina_bench --show
```

F2 abre Cabina y Esc vuelve. F7 cambia entre Resumen y Eventos;
F8 alterna entre todos los tipos y ocultar puntero en Eventos.
La ventana conserva los cuatro ultimos hechos. Los movimientos
consecutivos del puntero se agrupan en una entrada hasta que se observe
otro hecho (panel, espacio o recibo). No se usa un temporizador ni se
filtran eventos antes de mover el cursor. Cambiar el filtro o la vista
no corta la rafaga ni altera el historial. Los reemplazos se
muestran en FUERA DE VENTANA aun bajo filtro. Los contadores saturan
en 65535; la cifra no es una medida de perdidas de Ring 0 o USB.
El banco comprueba apertura, filtro, reemplazo y retorno a WAIT en
el mismo arranque. El movimiento probado copia 40 filas en Resumen,
96 en Eventos y no vuelve a enviar un cuadro completo.
Esta variante conserva el ELF del escritorio normal y reutiliza el
supervisor Q35 con el limite RX ajustado al cliente de prueba. El visor para informes de
audio sigue siendo `cabina_audio`; aun no alimenta este panel en vivo.

## Preguntas de hardware desde Windows

El pie de F2 indica `HOST CABINA_HW`. Esta primera consulta corre en el
host; el invitado aun no recibe un inventario completo. Sin argumentos
lee el informe Q35 registrado. Para consultar la PC actual:

```powershell
python -B -m tools cabina_hw resumen --source windows
python -B -m tools cabina_hw cpu --source windows
python -B -m tools cabina_hw ram --source windows
python -B -m tools cabina_hw pci --source windows
python -B -m tools cabina_hw usb --source windows
python -B -m tools cabina_hw desconocidos --source windows
```

`--json` conserva la fuente y el alcance. La ruta Windows agrupa nodos
PnP presentes por bus, modelo y clase, sin conservar la identidad unica
del nodo ni numero de serie. Un nodo USB no equivale necesariamente a
un dispositivo fisico distinto (puede ser una interfaz). RAM instalada,
visible y libre son cifras distintas; su coherencia no prueba las
celdas. `--source qemu` no consulta Windows ni eleva sus casos a metal.

## Apariencia y severidad

Neon es el tema por defecto: fondo morado oscuro, seleccion cian y un
borde de dos tonos fijo, sin animar ni repintar por el tema. Grafito y
Azul Menta siguen disponibles con `--theme grafito` o `--theme menta`
al ejecutar `python -B -m tools cabina_bench --show`. La paleta se fija
al construir la VM, sin estado ni puertas nuevas en el kernel.

El acento solo indica seleccion. El ambar identifica pendientes,
ventana incompleta y el rechazo deliberado `INVOKE -2`; no es un fallo
del sistema. El rojo se reserva para un fallo real observado; este
banco no pinta una alarma roja inventada. La pantalla actual conserva
su tipografia de framebuffer y las vistas Resumen/Eventos. La vista
Hardware completa de los mockups todavia no esta en este cliente.


## Vista Hardware en el invitado

```powershell
python -B -m tools cabina_bench --hardware --show
python -B -m tools cabina_bench --hardware
```

F2 abre la vista, F7 avanza, F8 retrocede y Esc cierra. Se navega entre
RAM, CPU, PCI, USB, GPU y Desconocido sin acceso a memoria fisica
arbitraria ni passthrough. La vista mantiene la paleta seleccionada
del banco. `--show` sin `--hardware` conserva Resumen/Eventos.

El arg de RAM/vCPU se valida antes de arrancar. El test lee por QMP
la memoria base y cantidad de CPUs de esa VM, confirma los seis
estados visuales y verifica el progreso del teclado USB hasta WAIT
en el invitado. Por eso los 128 MiB y 1 vCPU dicen CONFIGURADO, no
medido en metal. El detalle VGA no afirma aceleracion. PCI no es un
censo completo, y la RAM fisica, la GPU fisica y los sensores
siguen desconocidos. `cabina_hw` conserva las preguntas del host por
separado; no se presentan los datos de Windows como hechos de BMO.

### Contar RAM sin sumar la apertura VGA

`cabina_bench --hardware` compara las seis cargas ELF con la raiz
activa y comprueba las hojas de la apertura VGA del invitado. Son
23 paginas reservadas por la imagen: RX 8 KiB, solo lectura 24 KiB
y RW 60 KiB. La apertura VGA se cuenta aparte (469 paginas
mapeadas fuera de la RAM del invitado); no sumar esa direccion de
dispositivo a la RAM de BMO. Los marcos reservados no miden uso
dinamico, firmware, VRAM, RAM del anfitrion ni consumo en metal.

```powershell
python -B -m tools cabina_hw ram --run build/host/cabina-<id>/report.json
```

El comando vuelve a cotejar reserva, huella del ELF y tabla guardada
del mismo ensayo, no ejecuta un test destructivo de memoria.


## Tres pestanas en el mismo arranque

```powershell
python -B -m tools cabina_bench --tabs
python -B -m tools cabina_bench --tabs --show
```

F2 abre, F7 recorre Resumen, Hardware y Eventos, F8 recorre los
dispositivos en Hardware y Esc cierra. El banco abre RAM y PCI, pasa
a Eventos, coteja el retorno real `INVOKE -2` y vuelve al mismo
Resumen. Mantiene el recuento de RAM del mismo ELF y la apertura VGA
por separado. No agrega una puerta ni un prestamo de supervisor.

En Eventos F8 alterna el filtro de puntero. El registro compacto
conserva cuatro hechos recientes: navegacion de Cabina, lotes de
puntero y el rechazo de prueba recibido de INVOKE. No guarda teclas
ni coordenadas, y no mueve el cursor del escritorio en esta variante.
El aviso queda fijo aunque su entrada salga de la ventana; el panel
indica si se perdieron detalles. Una rafaga no repinta la lista si el
lote ya existe. `--hardware` y el modo habitual quedan separados para
cotejar sus contratos existentes.


## Recibo de audio en Eventos

```powershell
python -B -m tools audio_pair --live-game --stream-check
python -B -m tools cabina_bench --tabs --audio-report build/host/audio-pair-<id>/report.json --show
```

Sustituir `<id>` por la carpeta que imprime el primer comando.
F2 abre Cabina; F7 dos veces llega a Eventos. Sin `--show`, el banco
repite la navegacion y conserva las capturas y el reporte de QEMU.

El importador vuelve a cotejar el WAV y los dos testigos intermedios.
Solo proyecta el cuadro detenido y los bloques publicados y terminados.
El filtro de puntero no oculta el recibo. Este aparece rotulado como
un banco QEMU anterior: vive en el lector Rust de Cabina, no nace de
la sesion actual ni demuestra audio en vivo de la partida visible.
No agrega una puerta ni altera el perfil normal.


Ver el [contrato congelado de Cabina v0.1](CABINA-V01.md).
