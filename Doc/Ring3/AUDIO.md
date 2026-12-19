# Audio: voces, mezcla y reloj

Estado: PCM verificado en Q35. Sin dispositivo de audio en el invitado
ni instalacion en metal. El modo normal sigue mudo; el puente opcional
entrega el PCM del invitado a Windows.

## Lo que se rescata del BMO-X original

Revision local original: `6076bdefe`. Se revisaron
`docs/maestro/AUDIO_MAESTRO.md`, `docs/plan/PLAN_AUDIO.md`,
`platform/shared/bmo-amplificador/src/voces.rs` y el puerto
`toolchain/lang/c/expansion/doom/sobre/doomgeneric/bmo_sonido.c` /
`bmo_musica.c`. El original separa sonidos breves (voces sobre un banco
prestado) del flujo PCM, y da prioridad a la cadencia del consumidor.
El diario reporta un endpoint USB abierto a 48 kHz en Ryzen; abrirlo
por si solo no demuestra sonido audible. La leccion de la musica fue
no gastar el presupuesto del cuadro sintetizando la partitura.

BMO-X2_R conserva el reparto, no copia el driver ni lleva el mezclador
a Ring 0. Un servicio de Ring 3 reproduce voces; solo el futuro driver
posee el endpoint, IRQ y DMA. No se usa un beep como prueba de audio.

## Primer contrato

- **Banco y voz.** Efectos DMX desde el WAD de solo lectura, con rango,
  longitud, formato y frecuencia comprobados antes de tocar. Hasta 16
  voces con volumen y paneo, remuestreo lineal por fase entera y suma de
  mayor ancho; se satura una vez al convertir a S16.
- **PCM y entrega.** Stereo S16 a 48 kHz, 240 cuadros de audio por bloque
  (5 ms), cuatro bloques fijos. El productor llena la ranura y publica
  un recibo con generacion y secuencia. El consumidor recibe una vista
  de solo lectura; la ranura no vuelve al productor hasta liberarla.
  Cola llena no sobreescribe. Vacia entrega silencio y cuenta la falta.
  Un nuevo canal no acepta recibos viejos.
- **Reloj y limites.** El banco llama al sumidero desde las esperas HPET,
  no desde la salida de video. Mezclador y sumidero aun comparten
  contexto Ring 3: la prueba registra el atraso del servicio, no
  promete tiempo real. La copia al WAV existe solo para QMP.

## Evidencia

`python -B -m tools audio_contract_check` prueba cola llena, ranura
retenida, generacion caduca, cancelacion, silencio contado, paneo,
remuestreo y saturacion.

`python -B -m tools doom_usb_live --clock --audio` habilita el modulo
SFX de Doom, deja la musica apagada, envia Ctrl por el USB virtual y
extrae 80 bloques (400 ms) producidos por el invitado. Un oraculo
independiente coteja el primer bloque con el lump DSPISTOL de Freedoom.
El reporte incluye pico, saturacion, vacios y atraso. El WAV y la
licencia de Freedoom quedan junto al reporte del banco.

Siguiente hito: consumidor periodico que no dependa de que Doom vuelva
de una llamada, backend de audio virtual con DMA contenido y una
prueba audible de continuidad bajo carga. Medir primer sonido y cortes
del dispositivo antes de musica, efectos de escritorio o metal.

## Experimento: bloques de 1 ms

El reloj vive en el crate `bmo-ring3-audio`; ver [Crates de Ring 3](CRATES.md).

`python -B -m tools doom_usb_live --clock --audio-1ms` usa el reloj Rust
`no_std` en CPL3 y bloques de 48 cuadros stereo (192 bytes). Este reloj
usa HPET sin truncarlo a milisegundos y mantiene los vencimientos absolutos.
`--audio` usa 5 ms por defecto y los dos modos comparten el reloj Rust: se retiro el reloj C
duplicado. El mezclador C se conserva solo como referencia de host; el
invitado mezcla en Rust y aun usa el anillo PCM local en C. No se agregan
puertas ni se cambian fuentes de Ring 0.

Se compararon los 19 200 cuadros PCM capturados de cada modo, disparados
por Ctrl del USB virtual. Los SHA-256 del PCM fueron iguales:
`e9d41a7ddb14cd6559ac42225bc254c0063e8a3bd587073eacb6f9cf832e680f`.
El oraculo del WAD verifico los primeros 240 cuadros en ambos modos.
El banco de host prueba prestamos y mezcla de ambos tamanos, mas ausencia
de deriva y recuperacion acotada tras una pausa simulada de 22 ms.

Medicion historica de la primera comparacion, antes de retirar el reloj C:

| Modo Q35 | Bloques capturados | Hueco maximo entre llamadas | Atraso maximo de la cola |
| --- | ---: | ---: | ---: |
| C 5 ms | 80 | 23.68 ms | 20.01 ms |
| Rust 1 ms | 400 | 25.23 ms | 529.33 ms |

El hueco mide el intervalo real entre llamadas consecutivas al servicio
en el invitado. El atraso mide la deuda respecto al siguiente bloque,
no una pausa individual. La espera del lector de este perfil usa un
quantum de 6.25 ms; el servicio sigue esperando que Doom lo llame. En
estos ensayos los 400 ms de PCM se generaron por tandas, no con entregas
estables cada 1 ms. El contador sin vacios mide el anillo local, no
descarta cortes en un dispositivo, ya que este banco no tiene uno.
Mantener 5 ms como referencia. Para aprobar el modo de 1 ms, medir un
consumidor planificado de forma independiente, con Doom pausado y sin
sondeo continuo, y luego medir continuidad y latencia en un dispositivo.

## Escuchar en QEMU desde Windows

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen
```

Al ver `Audio Windows listo`, entra a la partida y dispara con Ctrl o el
boton izquierdo. Si el juego no recibe teclas, F4 recupera el foco. El
mezclador de BMO publica PCM S16 stereo a 48 kHz en un anillo de 128
bloques de 5 ms por defecto. El puente lo lee por QMP solo en localhost,
no escribe en el invitado y descarta bloques atrasados en lugar de
reproducirlos mucho despues. Windows recibe tandas de unos 20 ms con
WinMM WaveOut. No se
modifica el volumen ni se lleva el dispositivo a Ring 0.

El banco de Q35 comprobo 40 ms del flujo byte por byte contra la captura
del disparo. El puente interactivo completo envio tres tandas silenciosas
de 20 ms y Windows confirmo las tres. Esto no mide lo que llega al altavoz
ni garantiza continuidad.
No es un driver de BMO ni reproduce musica.
Siguiente prueba: consumidor independiente con el juego detenido, y
luego un backend de dispositivo virtual propio de BMO.

## Voces en Rust y camino hacia La Mesa

El original separaba voces y flujo PCM en `bmo-amplificador/src/voces.rs`,
y `PLAN_EL_SONIDO.md` separaba formato, mezcla y dispositivo.
`PLAN_LA_MESA.md` proponia dos niveles, grupo de app y pista declarada,
con ganancia, silencio y medidor por separado.

El nuevo mezclador Rust en CPL3 recibe canal, offset y extension del WAD
inmutable. Conserva hasta 16 voces sin punteros prestados ni asignaciones,
interpola la entrada a 48 kHz, suma en 32 bits y satura una vez a S16.
Una voz existente aplica los cambios de paneo y volumen por rampa de
hasta 128 cuadros (2.67 ms para el cambio completo). El ataque inicial
se conserva; no es un limitador ni filtro 3D.
Si el banco ofrecido no cubre una voz, la detiene sin leer fuera.

La prueba de Rust cubre banco truncado, interpolacion, dos voces
saturadas y continuidad de la rampa entre bloques. En Q35 el disparo
completo de 400 ms conserva el mismo PCM del mezclador C. Rust no
corrige los huecos de planificacion por si solo: la partida todavia
llama al mezclador. El siguiente apartado separa el consumidor en un
banco, antes de integrar ese camino con el juego.

## Dos pistas y ganancia maestra

Haz la prueba con el puente de Windows y ganancia de 100% por defecto:

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen --gain 100
```

F9 silencia o habilita la pista de pistola; F10 hace lo mismo con los
demas efectos (por ejemplo, puertas). Freedoom no declara una pista
de pasos: no se inventa una. El mezclador Rust calcula el pico
de cada pista luego de su propia ganancia y antes del maestro. La
prueba Q35 verifica los cuatro estados de la mascara con el teclado
USB; la de Rust verifica que silenciar una pista deje intacta la otra.

`--gain 500` multiplica por cinco la suma al final, sin tocar Windows.
Usa valores de 0 a 500. Si hay saturacion S16, el mezclador cuenta las
muestras recortadas. El limitador es opcional y esta apagado por defecto;
subir de 100% no garantiza mayor fidelidad. Para medir sin parlantes:

```powershell
python -B -m tools doom_usb_live --clock --audio --gain 500
```

## Sonda de consumidor separado

```powershell
python -B -m tools audio_pair
```

El LAPIC 2 hace un intercambio inicial y deja de publicar. En el otro
contexto el LAPIC 4 mantiene dos voces y entrega ocho bloques de 240
cuadros, precedidos por ocho WAIT de 5 ms sobre un canal sin novedades.
Los picos dan 32512 en cada pista; tras la rampa de silencio, la primera
cae a 0 y la segunda sigue en 32512. El banco verifica las dos raices y
sus pilas, llamadas del productor, los vencimientos y el PCM observado.

Solo esta sonda ensambla en `build/` una copia del marco de entrada SMP
con 3072 bytes de pila para su cliente. Las fuentes de Ring 0 y el
perfil normal no cambian, y no se instala en metal. El productor del
banco deja de enviar y espera activamente hasta el corte del ensayo;
el consumidor usa WAIT, no espera activa. No es Doom pausado ni un
driver de audio: falta conectar esta separacion a la partida antes
de prometer continuidad audible o agregar musica y 7.1.

## Bloques fijos de audio de 1 a 5 ms en la partida

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen --block-ms 1
```

`--block-ms` acepta 1, 2, 3, 4 o 5; se elige antes de arrancar y queda fijo
hasta cerrar QEMU. El valor por defecto es 5. Para comparar sin abrir los
parlantes, usa `--clock --audio --block-ms N`. `--audio-1ms` sigue siendo
un alias del banco sin ventana. La captura dura 420 ms, divisible por los
cinco valores. Cada bloque contiene 48 cuadros stereo por milisegundo.

El recuperador procesa como maximo 40 ms de PCM por llamada, sea cual sea
el bloque elegido. Asi el modo 1 ms no queda limitado a recuperar solo
ocho milisegundos cuando el bucle de juego tarda mas en llamarlo. Esto no
cambia la cadencia de Doom ni el tiempo de cuadro de MangoHud. Windows
sigue juntando bloques en tandas de 20 ms (21 ms con bloques de 3 ms),
asi que un bloque de 1 ms no equivale a latencia de salida de 1 ms.

Una pasada Q35 con el mismo disparo, HUD y compositor a ganancia 100%:

| Bloque | Bloques | Mayor hueco de servicio | Tanda de Windows |
| ---: | ---: | ---: | ---: |
| 1 ms | 420 | 26.68 ms | 20 ms |
| 2 ms | 210 | 24.03 ms | 20 ms |
| 3 ms | 140 | 24.15 ms | 21 ms |
| 4 ms | 105 | 25.96 ms | 20 ms |
| 5 ms | 84 | 25.03 ms | 20 ms |

Los cinco PCM son identicos (20 160 cuadros); no se alcanzo el limite de
recuperacion ni se recortaron muestras en esa pasada. Los huecos se miden
en el reloj del invitado, no en altavoces. No es una comparacion de FPS
ni una garantia de plazos de tiempo real.

## Pausa del motor, medidores y limitador

```powershell
python -B -m tools doom_usb_live --clock --audio --pause-audio-test --hud --compositor
```

Tras admitir el primer disparo, el banco detiene el avance de Doom
por al menos 500 ms de HPET. No se admite un solo tic ni cuadro de video
nuevo durante la pausa. El bucle de Ring 3 usa solo el reloj y la espera
del lector para atender el audio. Se verifican los 84 bloques de 5 ms
del disparo y la reanudacion del video. La pausa no se suma al reloj
del juego. Es una cesion cooperativa en el mismo contexto, no la prueba
de que una tarea colgada en codigo arbitrario pueda ser desalojada.

`accepted_to_mix_ms` usa dos lecturas HPET: desde que se admite la voz
hasta que queda listo el primer bloque mezclado. No mide salida por
Windows ni por los altavoces.

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen --gain 200 --limit --meter
```

`--meter` muestra en consola los picos sostenidos de pistola y efectos
antes del maestro, mas recortes de muestras y cuadros atenuados por el
limitador. `--limit` reduce ambos canales juntos al superar el techo S16
de magnitud 32760 y recupera ganancia de forma gradual. No modifica el
volumen de Windows. Es un techo de muestras sin anticipacion, no un
limitador de pico verdadero ni normalizacion de sonoridad.

## Sonda de atasco sin ceder el turno

```powershell
python -B -m tools doom_usb_live --clock --audio --stall-audio-test --compositor
```

La sonda admite el primer disparo real, guarda el tic y el cuadro de Doom
y entra en un `JMP` sobre si mismo. No hay llamadas de Doom ni espera
cooperativa dentro de ese bucle. Solo el temporizador del perfil Q35
experimental puede cambiar ese PC especifico a una entrada conocida de
Ring 3. El trabajador toma otra region de pila, conserva la del motor
y completa los 84 bloques de 5 ms antes de devolver el control. El banco
verifica que no avanzo un tic ni cuadro durante el atasco, que el video
reaparece y que el PCM sigue igual a la referencia.

El control reconstruye la misma imagen sin ese desvio. Debe observar
el JMP en CPL3 y por lo menos doce interrupciones de reloj, sin nuevo
PCM ni video. Asi no basta con mover la pausa a otra funcion de Doom.

El desvio vive en la imagen generada en `build/`, no en los perfiles
normales ni en el binario instalable. No agrega syscalls, mantiene
los limites RX y no acepta destinos elegidos por la aplicacion.
Este banco prueba una instruccion fija y una pila aparte en el mismo
espacio de direcciones. No demuestra recuperacion ante cualquier
cuelgue, aislamiento entre procesos ni continuidad del altavoz fisico.

## Banco de Freedoom en otro espacio de direcciones

```powershell
python -B -m tools audio_pair --isolated-voice
```

La variante SMP usa el `DSPISTOL` completo del WAD fijado; no incluye una
copia del WAD ni de sus muestras en Git. El productor de prueba manda una
palabra versionada con generacion, indice de sonido, voz, volumen,
paneo y pista. El consumidor rechaza una generacion caduca y un indice
no concedido. Los offsets y las longitudes solo existen en su tabla. Acepta la tercera
peticion y mezcla 104 bloques de 5 ms sin que el productor vuelva a llamar.
Un oraculo independiente coteja todas las muestras por su testigo de PCM
y se comprueba que la voz se agoto. Son 24 960 cuadros de audio, no un
resultado de latencia de altavoz.

QEMU verifica dos CR3 y que las PTE de las pilas sean privadas. Las tres
hojas del banco aparecen **solo** en el consumidor, de solo lectura y no
ejecutables; en el productor estan ausentes. Al vencer la sesion se
verifica que las tres hojas se retiren. El mapa y el plazo ampliados se
ensamblan en una copia de prueba bajo `build/`. No se agrega una llamada
ni se modifica NASM del perfil normal.

El productor es una sonda, no el motor Doom en partida; tampoco usa su
heap real. Esta es la prueba del prestamo e IPC entre espacios de
direcciones. El puente audible y el banco del atasco de la partida siguen
siendo pruebas separadas hasta conectar el productor real al proceso de
audio.

## Reproducir la orden real de la partida en el proceso aislado

```powershell
python -B -m tools doom_usb_live --clock --audio --hud --compositor --replay-isolated
```

El primer arranque usa DoomGeneric y el USB virtual para disparar.
El adaptador C construye una palabra de 64 bits de `VoiceOrder`. Rust
valida su version, generacion y parametros y resuelve el indice usando
su tabla de recursos. El reporte conserva los ocho bytes de la orden
junto con la captura PCM de 420 ms. No se envian punteros de la app.

El segundo arranque reproduce esa palabra exacta en el servicio del
banco SMP. La raiz de audio tiene el sonido autorizado en tres paginas
R/NX; el productor no recibe esas paginas. Se cotejan los 20 160 cuadros
iniciales con el PCM del juego y se verifica la voz completa con un
oraculo independiente. Tambien se rechazan generacion vieja e indice
no concedido, y se verifica la revocacion. El comando no abre altavoces.

Este comando usa **dos arranques de verificacion**. La sonda SMP de
abajo comprueba el reenvio directo sin salir del invitado.

## Cerrar y volver a abrir el proceso de audio

```powershell
python -B -m tools audio_pair --restart-voice
```

En un solo arranque SMP, dos sesiones abren y cierran el prestamo
del mismo banco. La segunda recibe el token IPC del primer canal y la
palabra de voz anterior; ambos se rechazan. Antes de la orden nueva el
mezclador produce silencio. Luego mezcla la voz completa de la
generacion 2 con mitad de volumen. Se cotejan los 24 960 cuadros de
cada sesion con un oraculo y se comprueban las doce recargas finales
y la retirada de las hojas del banco. Para repetir con una orden
capturada en Doom, agrega `--from-doom ruta/al/report.json`.

Esta sonda usa el cierre y reapertura existentes del perfil SMP.
Las tres hojas solo se vuelven a prestar si estaban ausentes; se
devuelven al cerrar. No cambia fuentes de Ring 0. Mide semantica de
sesion y PCM, no entrega en tiempo real: la mezcla de esta sonda es
offline y el productor no es la partida interactiva. Falta integrar
el canal y la reproduccion en vivo de `--listen`.

## Doom real y el mezclador en el mismo arranque SMP

```powershell
python -B -m tools audio_pair --live-game
```

El DoomGeneric real carga MAP01 con su IWAD, heap y pila propios en el
LAPIC 2. Una entrada Ctrl de prueba provoca el disparo. El productor
envia una sola orden de voz por INVOKE y queda en un bucle sin ceder.
En el LAPIC 4, el mezclador Rust toma esa orden, renderiza la voz
completa en 104 bloques de 5 ms y coteja 24 960 cuadros stereo con un
oraculo independiente. No se reproducen reportes de un arranque anterior.

Se comprueban las dos raices CR3 y sus tablas completas: el mezclador
no ve el heap, la pila ni el IWAD de Doom y recibe solo el banco
autorizado R/NX. Estas extensiones de mapa se ensamblan solo en
`build/` para QEMU; no agregan syscalls ni cambian el perfil instalable.

La sonda es **sin ventana, con entrada de prueba y sin salida a
altavoces**. Cierra el IPC en vivo dentro de BMO, no la conexion de ese
proceso a `--listen` ni el soporte USB de la partida SMP.

### PCM verificable y explicacion de Cabina

El mezclador exporta 104 bloques del disparo en una ventana acotada
de 25 paginas RW/NX, sin mapeo de Doom. El banco detiene QEMU tras
completar la voz y lee esa memoria fisica; compara los 99 840 bytes
con el oraculo y coteja el testigo del mezclador. Luego confirma la
retirada de esas hojas y las tres del banco de sonidos. No se concede
la ventana a un dispositivo ni se promete limpiar/reusar sus marcos
en otra sesion con este banco.

El reporte y `run/freedoom-disparo-aislado.wav` quedan juntos con la
licencia de Freedoom. El WAV contiene PCM generado por Rust en el
invitado, no una reconstruccion del oraculo. Para explicar la corrida:

```powershell
python -B -m tools cabina_audio build/host/audio-pair-<id>/report.json
```

Agrega `--json` para ver los testigos. Cabina lee el reporte en Windows
y verifica el formato y la huella del WAV. No se presenta como una traza
continua, un dispositivo de audio o una medicion de latencia. La partida
interactiva `--listen` conserva su ruta original.

### Escuchar la ruta SMP sin reproducir un archivo

```powershell
python -B -m tools audio_pair --live-game --stream-check
python -B -m tools audio_pair --live-game --listen
```

El primer modo lee el flujo sin abrir un dispositivo. El segundo abre
WaveOut en Windows y entrega tandas de 20 ms desde memoria QEMU.
El lector solo toma bloques ya publicados e inmutables en este banco
finito; espera el drenaje de Windows sin regenerar audio ni abrir el
WAV. El primer grupo se entrega antes de terminar la produccion. Se
verifican los bytes entregados contra la captura final y el oraculo.
El reporte separa entrega a Windows de salida por un dispositivo BMO.
No mide lo que llega al altavoz. Sigue siendo el disparo de prueba sin
ventana: la partida Q35 y su `--listen` conservan la ruta anterior.

### Explicar por que el disparo termina tras detener Doom

Los modos `--stream-check` y `--listen` observan ahora el motor y el
mezclador al leer la primera tanda. QMP guarda dos testigos acotados:
Doom ya detuvo su contador justo tras enviar la orden, y Rust acepto
los mismos ocho bytes y publico bloques, pero aun no termino. Se
contrasta el cuadro del motor y la orden con la captura final y se
requiere que no hayan cambiado. Cabina relee ambos testigos y el WAV
antes de explicar la secuencia por ese identificador de orden.

El relato distingue "orden aceptada", "mezcla completada" y "buffers
devueltos por Windows" (solo `--listen`). No infiere latencia acustica
ni presenta las lecturas de QMP como un registro continuo del kernel
o una partida con teclado/ventana. El banco sigue siendo de una sola
orden real en una sesion; el recibo no es un ID global entre arranques.


## Cabina Audio durante la partida

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen
python -B -m tools doom_usb_live --clock --audio --hud --compositor
```

Cabina Audio aparece debajo de Freedoom. Ctrl dispara; F4 devuelve
el foco si se libero. Las dos voces de pistola recientes tienen IDs
distintos. PEDIDO ACEPTADO PCM FIN significa que Rust admitio la voz,
publico PCM que incluyo esa voz y termino de mezclarla. CORTADO y
RECHAZADO no cuentan como FIN. No se registra una entrada por bloque.
La region de Cabina solo se vuelve a enviar al cambiar un recibo
o cuando el compositor repinta todo.

El banco hace dos pulsaciones USB y verifica IDs, bloques distintos,
dos filas en VGA y un giro posterior del jugador. El recibo es de
la mezcla del invitado, no de la llegada al altavoz ni de un mezclador
en otro espacio de memoria. El banco aislado y el recibo historico
de Eventos de Cabina siguen siendo pruebas separadas.


## Ruta Audio: mezcla, puente y Windows

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor --listen --audio-route
python -B -m tools doom_usb_live --clock --audio --hud --compositor --audio-route-test --gain 0
```

Cabina Audio sigue debajo de Freedoom. La Ruta Audio aparece en la
consola que lanza el juego: el anfitrion coteja IDs y rangos con QMP
y WaveOut. No escribe en el invitado ni agrega llamadas de Ring 0.

Distingue pendientes del puente, leidos, en cola de Windows, devueltos
por Windows, descartados por atraso y sin evidencia. Arrancar tarde
o perder el historial de un rango no prueba que se perdio el audio.
Los buffers cancelados por Reset al cerrar no cuentan como devueltos
normalmente. Un buffer devuelto no prueba sonido en el altavoz.

El banco sin ventana usa WaveOut real con ganancia cero opcional.
Prueba una primera voz devuelta y una segunda mezclada mientras
el puente esta pausado. Al reanudarlo la segunda voz queda fuera
del presupuesto de atraso y se registra perdida, no entregada.

- [Banco de delegacion AC97 en QEMU](AUDIO-DELEGADO.md).
