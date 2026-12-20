# Delegacion de audio: motor AC97 emulado

Primer banco de dispositivo, separado del arranque normal y del mezclador
en Ring 3. No usa el puente WinMM, ni los altavoces, ni ejecuta Doom vivo.
La sonda carga el mismo PCM que se verifico en el banco independiente de
Freedoom. Se arranca solo en Q35 con QEMU TCG; comprueba la firma del
hipervisor, el ID del dispositivo y la ubicacion de la imagen antes de
programar los puertos. Sin IOMMU del invitado en esta sonda aislada, sin
driver nativo y sin instrucciones nuevas en Ring 0 de BMO.

    python -B -m tools audio_delegate --report build/host/audio-pair-rxuilpl9/report.json

La ruta apunta al recibo del banco local de audio existente; puede
sustituirse por otro recibo con los mismos 24960 marcos de referencia
y su WAV. El banco comprueba su SHA, 48000 Hz, dos canales y PCM de 16
bits. Los bloques del mezclador eran de 5 ms; son distintos de los
periodos DMA de 20 ms de este ensayo. El dispositivo recibe 30 periodos:
26 de PCM y cuatro de silencio como guarda. El descriptor y el audio
salen de la imagen de prueba, no de un disco fisico.

## Ver el lote en CABINA

    python -B -m tools cabina_bench --tabs --delegate-report Reports/amd-audio-delegate.json --show

F2 abre CABINA; F7 avanza a Hardware y de nuevo a Eventos. El panel
muestra el orden de los puntos de control, no un cronometro: listo,
asignado a AC97, CPU y DMA avanzando durante el mismo intervalo, y PCM
terminado. El color cian no implica metal ni audio en vivo; la fuente
dice QEMU ANTERIOR. Espera, IRQ y latencia fisica figuran como NO MEDIDO.
El importador comprueba geometria, suma CPU, avance DMA, identidad del
PCM y el control sin RUN; una contradiccion no se convierte en recibo
visible. No cambia el contrato de voz de CABINA v0.1.

## Que prueba

- Tras armar el motor, una lectura obtiene su posicion inicial. El CPU
  ejecuta 32000000 pasos de un lote de aritmetica, sin E/S dentro del
  bucle, y guarda una suma verificable. Una segunda lectura confirma
  que el dispositivo avanzo mientras el CPU hacia ese otro trabajo.
- Con RUN apagado, se repiten el lote y las lecturas sin avance y sin
  muestras WAV. Con RUN activo, la captura contiene los 24960 marcos
  de referencia bit por bit. El banco no mide latencia ni ahorro CPU.
- Para este QEMU, al cerrar quedaron a cero las longitudes RIFF y data.
  Se conserva el original; solo si el encabezado y el alineamiento
  coinciden se reconstruyen ambas longitudes en una copia. No se
  modifica el PCM. Ver [recibo](../../Reports/amd-audio-delegate.json).

El diseno toma el modelo [AC97 de QEMU](https://github.com/qemu/qemu/blob/master/hw/audio/ac97.c)
como dispositivo de ensayo, no como especificacion de la placa Ryzen.
El arranque experimental programa por E/S y luego comprueba el
agotamiento por sondeo acotado. Todavia no hay WAIT desde Ring 3,
interrupcion de fin, revocacion DMA por IOMMU ni alimentacion en vivo.
La siguiente prueba es mover la preparacion a un servicio Ring 3,
entregar un prestamo DMA acotado, esperar el acuse del dispositivo y,
solo entonces, reciclar el bufer. Separar siempre avance de la DMA,
consumo del bufer y reproduccion fisica.

## Esperar el aviso en vez de sondear AC97

    python -B -m tools audio_delegate --irq --report build/host/audio-pair-rxuilpl9/report.json

Modo experimental separado del banco anterior. En Q35 TCG el firmware
entrego AC97 por INTx, linea 10. La prueba espera con STI/HLT. El handler
solo acepta DCH/LVBCI del dispositivo, reconoce el estado y enmascara la
linea; el PIT proporciona el limite de espera por una puerta distinta.
Durante la espera, el bucle no lee AC97. El PIT sigue siendo periodico;
no confundir ausencia de sondeo del dispositivo con ausencia de
despertares de reloj.

| Caso | IRQ AC97 | Fin de la espera | WAV |
| --- | ---: | --- | --- |
| RUN con aviso | 1 | Dispositivo | PCM exacto |
| RUN sin aviso | 0 | Plazo del reloj | PCM exacto |
| Sin RUN | 0 | Plazo del reloj | Sin muestras |

El control intermedio prueba que salida PCM correcta no basta para
atribuir el despertar a la IRQ. Ver [recibo](../../Reports/amd-audio-delegate-irq.json).
Sigue siendo una sonda privilegiada de laboratorio: no verifica WAIT de
un servicio CPL3, prestamo/revocacion IOMMU ni IRQ en metal. Lo siguiente
es un plazo de un solo disparo y entregar ese recibo a un servicio de
Ring 3 antes de considerar un controlador de produccion.

## Un solo aviso de respaldo (RTC)

    python -B -m tools audio_delegate --oneshot --report build/host/audio-pair-rxuilpl9/report.json

Alternativa Q35 TCG: PIT enmascarado; el reloj virtual solo habilita la
alarma RTC. Se fija a los segundos actuales mas tres (modulo 60) y se
retira al completar AC97 o al recibir la alarma. El handler comprueba
IRQF y AF en registro C; una bandera de actualizacion presente no
implica otro despertar. No se usa el RTC de la placa fisica.

- Audio normal: una IRQ AC97, cero IRQ de reloj, PCM exacto.
- Audio sin aviso: cero IRQ AC97, una sola alarma de reloj, PCM exacto.
- Motor sin RUN: cero IRQ AC97, una alarma de reloj, WAV sin muestras.

Ver [recibo](../../Reports/amd-audio-delegate-oneshot.json). Esto elimina
los despertares periodicos de la espera de la sonda; no mide latencia del
Ryzen ni instala una politica de reloj del sistema. Falta entregar el
acuse mediante WAIT de Ring 3 y retirar y verificar los permisos DMA
antes de reciclar un bufer, incluso tras vencimiento, cancelacion o
reinicio del servicio.

## Vencimiento con DMA activa y reapertura en la misma VM

    python -B -m tools audio_delegate --reopen --report build/host/audio-pair-rxuilpl9/report.json

El primer lote virtual esta silenciado a proposito y no puede avisar
por IRQ. La alarma vence con la DMA todavia activa: el dispositivo
ya cambio de descriptor y DCH sigue a cero. La compuerta del banco
niega reutilizar la lista de descriptores en ese momento. Despues el
supervisor desactiva RUN, lee DCH, deshabilita PCI Bus Master Enable y
lo confirma por lectura. Solo entonces cambia la generacion: la vieja
se rechaza y la nueva se admite. Se comprueba BDBAR antes y despues,
no solo que los dos lotes tengan igual tamano.

El segundo lote reutiliza la misma lista fisica en el mismo arranque.
El WAV contiene el segundo clip completo bit por bit, sin muestras no
nulas fuera de el, y recibe una IRQ de AC97 y ninguna del reloj.
[Recibo de reapertura](../../Reports/amd-audio-delegate-reopen.json).

El PCM permanece inmutable; lo que se reescribe es la lista de
entrega. Esto prueba el retiro para el AC97 emulado, no la revocacion
IOMMU ni el drenaje en una placa real. La comprobacion de generacion
es interna de la sonda; no es una IRQ vieja inyectada ni se ha conectado
aun a un servicio CPL3 o a una partida en vivo.

## Consumir el resultado desde Rust en Ring 3 (Q35)

    python -B -m tools audio_delegate --ring3 --report build/host/audio-pair-rxuilpl9/report.json

La sonda arranca el dispositivo en supervisor y entra a un cliente Rust
CPL3 por IRET. El cliente solo recibe un handle fijo de prueba: ninguna
pagina PCM, lista DMA, MMIO o puerto del dispositivo. QMP coteja el mapa
completo al final: dos hojas de usuario, codigo RX y pila RW/NX.
Se conserva la puerta WAIT (selector 0) e INVOKE (selector 1) en el
banco, sin tocar el kernel normal. Se verifica el sitio de retorno, la
pila y el handle; un handle distinto se rechaza antes de consumir nada.

| Caso | Resultado Rust | Aviso de origen | WAV |
| --- | ---: | --- | --- |
| Fin de audio | 0 | IRQ AC97 | PCM exacto |
| Audio sin aviso | -4 | RTC | PCM exacto, no acredita IRQ |
| Motor sin RUN | -4 | RTC | Sin muestras |
| Cancelar durante DMA | -6 | INVOKE de cancelacion | Silenciado para el control |

En el caso de cancelacion el motor estaba avanzando, se retiro RUN y se
confirmo DCH. No se devuelve ni se reutiliza el prestamo desde el cliente
Rust. El recibo final verifica que el cliente vio el motivo correcto; no
se infiere a partir del WAV. [Recibo de cuatro arranques](../../Reports/amd-audio-delegate-ring3.json).

Pendiente: unir la reapertura y revocacion del prestamo al cliente
residente, programar un dominio IOMMU acotado y probarlo con audio
continuo y el juego activo. El banco no es un driver de produccion
ni una prueba del dispositivo fisico.

## Reabrir y continuar el mismo cliente Rust

    python -B -m tools audio_delegate --ring3-reopen --report build/host/audio-pair-rxuilpl9/report.json

Un solo arranque Q35 y un solo cliente CPL3. En la primera generacion,
WAIT devuelve -4: vence el plazo con el AC97 virtual leyendo el lote
silenciado. El supervisor conserva el marco y la pila del cliente y
no devuelve el prestamo. Verifica DCH, corta PCI Bus Master Enable,
reinicia el canal, rearma la misma lista fisica y solo entonces habilita
la siguiente generacion.

El cliente continua despues de la llamada en la que quedo suspendido,
recibe el permiso nuevo y prueba que el permiso *de su primer WAIT*
se rechaza. El segundo WAIT devuelve 0 por la IRQ del dispositivo, sin
alarma y con el PCM completo byte por byte. QMP verifica el mapa CPL3
sin acceso al PCM ni a descriptores. [Recibo](../../Reports/amd-audio-delegate-ring3-reopen.json).

El corte de Bus Master Enable del dispositivo virtual no sustituye la
revocacion IOMMU. Queda probar la retirada de las traducciones y la
recuperacion integrada con el mezclador y una partida, antes de pasar
a una prueba de controlador fisico.

## Revocacion AMD-Vi entre las dos generaciones de Ring 3

    python -B -m tools audio_delegate --iommu --report build/host/audio-pair-rxuilpl9/report.json

Variante Q35 TCG del mismo cliente suspendido. La unica entrada con
traduccion valida pertenece a AC97 (00:1b.0). Puede leer una pagina
exclusiva de descriptores y 29 paginas del PCM; no se conceden permisos
de escritura ni hojas del cliente. La primera generacion usa la IOVA
0x1000 para su lista, la segunda 0x40000, sobre los mismos marcos fisicos.

La alarma vence con el motor activo. Despues de confirmar DCH y cortar
Bus Master Enable, se retiran las 30 hojas y se espera el acuse escrito
por AMD-Vi. El control solicita brevemente la lista retirada a la misma
funcion, sin conceder ninguna hoja nueva: la traza registra rechazo en
0x1000 y 0x1004, sin traduccion. Se detiene el control y recien entonces
se concede la ventana de la segunda generacion. El mismo cliente Rust
rechaza el handle viejo, espera al dispositivo y obtiene el clip exacto.
Al finalizar, el banco retira las hojas nuevas y verifica otra vez el
acuse y la tabla vacia. Ver [recibo](../../Reports/amd-audio-delegate-iommu.json).

La traza valida cada base de pagina que devolvio la unidad y el RID.
El acuse de Completion Wait no se infiere del WAV: se verifica tanto
la palabra escrita en RAM como la posicion de la cola. Referencia:
[especificacion AMD IOMMU, rev. 3.10](https://docs.amd.com/api/khub/documents/GD6kOXjzWsek8QUbn_qMvg/content#page=125).
No es una instalacion fisica ni un controlador para la placa. Falta
integrar audio continuo con el servicio residente y el juego, un censo
seguro del grupo PCI real y las pruebas de dominio e IRQ en metal.

## Recuperar el transporte mientras Freedoom sigue jugando

    python -B -m tools doom_usb_live --audio --clock --hud --compositor --audio-recovery-test

Banco Q35 en el mismo arranque con Doom CPL3, compositor, USB y mixer
Rust. Usa un capturador diagnostico por QMP; no usa WinMM, el altavoz
ni AC97 para esta variante. Se dejan de leer los bloques mientras el
segundo disparo se mezcla, se comprueba su atraso y se reabre el
capturador con otra generacion. Los bloques descartados no regresan
al flujo. El tercer disparo se captura entero y se compara byte por byte
con los bloques del anillo del invitado; se guarda en un WAV.

El banco envia W antes, durante y despues del corte y exige que avance
la pose, el contador de teclado y el cuadro. Conserva tres lecturas
del p99 HPET del HUD, cuyas ventanas pueden solaparse. No convierten el
retardo QMP hasta observar el cambio en latencia de teclado a monitor
ni prueban una mejora estadistica, una reduccion de cortes fisicos o
rendimiento del Ryzen. Ver [recibo](../../Reports/doom-audio-recovery.json).

El control de revocacion AMD-Vi con AC97 sigue siendo un banco aparte.
Aqui el fallo es del transporte diagnostico, no una revocacion DMA en
una partida. Para cerrar ambos juntos falta el controlador de salida
residente conectado al anillo del juego, aplicando el prestamo DMA y
su acuse antes de reciclar cada bloque.

## Llevar el PCM recuperado al AC97 virtual

    python -B -m tools doom_usb_live --audio --clock --hud --compositor --audio-recovery-test
    python -B -m tools audio_delegate --iommu --recovered-report build/host/<captura>/report.json

Usar el directorio impreso por el primer comando. El segundo abre otro
Q35, valida el recibo y el WAV asociado y no remuestrea. Rechaza muestras
alteradas, rutas externas, entregas incompletas o un recibo de otro tipo.
El dispositivo virtual devuelve los 24000 cuadros estereo recuperados
sin cambios, con IRQ10 tras retirar el prestamo anterior. El testigo de
avance DMA se lee antes y despues del lote CPU; el WAV no sustituye
ni el testigo ni los acuses de revocacion.

[Recibo de captura](../../Reports/doom-audio-recovery-for-ac97.json) y
[recibo del AC97](../../Reports/amd-audio-delegate-recovered.json). El campo
same_boot corresponde a las dos generaciones del fixture AC97. El campo
recovered_source.scope identifica los dos arranques independientes de
captura y reproduccion. No demuestra salida en vivo durante el juego,
uso de altavoces ni audio fisico.

## Primer clip AC97 en la misma partida Q35

    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-test

Variante experimental sin HUD y sin instalacion. El adaptador CPL3
llena una reserva de 22 paginas con los primeros 420 ms de un disparo
real de Freedoom. Publica el clip una vez. AMD-Vi concede al AC97
virtual solo lectura de esas paginas y su lista de 23 descriptores,
en un dominio distinto del xHCI. Invalida ambas entradas PCI antes de
activar sus motores. Los dos ultimos descriptores llevan silencio para
que el sumidero WAV termine de recoger la cola del disparo. No se usa un WAV para alimentar al
dispositivo: el WAV de QEMU es el resultado que compara el banco.

El cliente consulta el bit de fin, no espera con la partida bloqueada.
El banco exige entrada USB y un cuadro presentado durante la salida.
Se deshabilita el bus master al terminar; el mismo permiso no puede
volver a arrancar. No se recicla el bufer ni se cambia su IOVA en esta
variante. Tampoco hay IRQ de fin, servicio separado del motor, audio
continuo ni controlador fisico. El perfil base mantiene su contrato;
esta variante experimental cierra USB ante un fallo en vez de reabrirlo.

[Recibo del mismo arranque](../../Reports/doom-ac97-live.json).

## Cola circular AC97 con devolucion por IRQ en partida

    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-queue-test
    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-queue-test --ac97-hold-irq

El cliente de banco CPL3 toma cuatro bloques Rust de 5 ms para cada
periodo de 20 ms. Mantiene hasta 16 periodos publicados y usa una arena
dedicada de 32 ranuras, de solo lectura DMA. El AC97 virtual se coloca en
00:0a.0 para usar IRQ11 sin confundirla con la de xHCI. El supervisor
valida el marco de reposo, el origen PIC y el estado AC97; conserva
CIV/LVI/SR junto al contador de IRQ. El cliente calcula las devoluciones
solo desde esa instantanea, nunca desde el reloj ni desde un sondeo
de la posicion viva. Puede observar menos IRQ que periodos: el contador
CIV permite reconocer varios periodos en el mismo acuse.

En el banco positivo se verifican 96 periodos (1,92 s de audio), tres
disparos, 64 reusos de ranura y teclado y video activos. Un alto antes
del fin del ultimo lote invalida la prueba. Se compara todo el tramo
entre el primer y el ultimo cuadro no nulo, incluido el silencio
intermedio. Los silencios externos pueden variar por el backend WAV.
Se verifica el corte de bus master al final. No se revoca el dominio
mientras se reciclan ranuras propias del mismo dispositivo.

En el control se mantiene IRQ11 enmascarada. El dispositivo alcanza a
leer los 16 periodos iniciales, pero se observan cero devoluciones y
cero reusos, con video activo. No es todavia una prueba de recuperacion
del corte ni de audio fisico. Es una ejecucion acotada con el cliente
dentro del programa de banco; falta separar el servicio y cerrar la
revocacion y reapertura en vivo.

[Positivo](../../Reports/doom-ac97-queue.json) y
[control sin IRQ](../../Reports/doom-ac97-queue-hold.json).

## Reapertura AC97 sin reiniciar Freedoom

    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-recover-test

El banco deshabilita INTx en la primera generacion, no en el teclado.
Publica 240 ms de silencio y deja atras 80 ms del disparo real.
El reloj HPET marca el vencimiento a 160 ms. No se inventa un acuse:
el invitado exige DMA aun activo, quita RUN, confirma DCH, corta PCI
Bus Master Enable y rechaza el handle previo. Una INTx atrasada sin
estado AC97 no devuelve ranuras. Se guarda el testigo de PCM no leido.

El motor sigue presentando y responde al teclado durante el corte. El
segundo disparo, posterior al descarte, inicia otra generacion con IRQ.
Se reutiliza la misma arena privada solo tras detener y cerrar el
dispositivo; se comprueba que no hay lecturas DMA entre las dos
generaciones y que el WAV solo contiene la forma de onda nueva. Esto
es recuperacion de una interrupcion que no llego al invitado, no
recuperacion del controlador fisico ni revocacion de las traducciones
AMD-Vi. Para prestar la memoria a otro cliente se requeriria retirar
las hojas y esperar su invalidacion.

[Recibo de reapertura](../../Reports/doom-ac97-recover.json).

## Revocar las dos ventanas AMD-Vi durante una partida

    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-recover-test --ac97-revoke-dma
    python -B -m tools doom_usb_live --audio --clock --compositor --ac97-recover-test --ac97-revoke-dma --ac97-no-retire-ack

La variante conserva la arena dedicada, sin prestarla a otro proceso.
Al vencer la primera IRQ, BMO confirma DCH y Bus Master apagado, borra
las 31 hojas (lista y PCM) del dominio de audio e invalida las 31 IOVA.
Solo el acuse escrito por AMD-Vi, junto al avance de la cola, permite
cerrar la generacion. La tabla esta vacia durante el corte, y al disparar
de nuevo solo se publica el rango de IOVA que empieza en 0x40000. El
rango anterior empezaba en 0x1000. Se cierra igualmente el nuevo rango
al terminar. USB conserva un dominio diferente y el banco verifica
entrada y video durante el corte.

El control cambia solo el inmediato que quita Store del primer acuse.
Se ejecutan las 31 invalidaciones, pero la celda de acuse sigue en el
valor de arranque: el banco se detiene, con DMA deshabilitado, sin
entregar otro permiso ni reciclar la arena. Es un fallo cerrado del
banco, no una promesa de fluidez sin un acuse de la unidad.

El ensayo positivo conserva el PCM nuevo, sin repetir el viejo.
Los archivos de [reapertura](../../Reports/doom-ac97-revoke.json) y
[control sin acuse](../../Reports/doom-ac97-no-retire-ack.json)
distinguen permiso revocado de permiso no verificable. Todavia no se
prueba una entrega a un cliente diferente ni audio en metal.

## Traspaso de un marco DMA a un segundo servicio Rust

    python -B -m tools audio_delegate --handoff --report build/host/audio-pair-rxuilpl9/report.json
    python -B -m tools audio_delegate --handoff --handoff-no-ack --report build/host/audio-pair-rxuilpl9/report.json

Banco Q35 separado de la partida. A lee una pagina PCM por su alias
CPU de solo lectura; no tiene acceso a descriptores, tablas ni puertos.
El banco usa esa misma pagina durante el DMA. Al terminar, se quita la
PTE de A y se recarga CR3 sin PCID. Se apaga Bus Master, se retiran las
hojas AMD-Vi y se requiere el acuse escrito. Solo entonces se borra el
marco completo por un alias supervisor temporal RW, y vuelve a RO en
esa vista antes de entrar a B.

B es otro programa Rust CPL3, con CR3, mapa de usuario, codigo y pila
propios. Comprueba que los 4096 bytes sean cero, rechaza el permiso
anterior y escribe una marca en el mismo marco fisico. La prueba
inspecciona los mapas finales de ambos servicios y el contenido fisico.
Sin el acuse final A pierde su acceso, pero la pagina no se borra ni se
entrega y B no llega a ejecutarse.

[Traspaso](../../Reports/amd-audio-handoff.json) y
[control sin acuse](../../Reports/amd-audio-handoff-no-ack.json).
Esto no conecta aun el servicio Rust aislado al AC97 en la partida.

## Repeticiones y cadencia

    python -B -m tools doom_ac97_stress --runs 3
    python -B -m tools audio_pair --live-game --stream-check
    python -B -m tools doom_usb_live --audio --clock --hud --compositor
    python -B -m tools doom_usb_live --audio-1ms --clock --hud --compositor

Los [tres arranques repetidos](../../Reports/doom-ac97-stress.json) de
AC97 completaron la revocacion, sin underruns y con la misma huella PCM.
El plazo observado por el invitado no mide cuanto tarda en oirse audio.
El [mezclador separado](../../Reports/amd-audio-isolated-recheck.json)
sigue publicando PCM si se detiene Doom. Su salida se captura del
invitado, no pasa por AC97.

El [cotejo de 1 y 5 ms](../../Reports/doom-audio-cadence-qemu.json)
produce el mismo tramo PCM de 20160 cuadros. Cada p99 es una ventana
de una sola ejecucion QEMU. No valida latencia audible, carga de
MASTER ni el controlador de la placa.

## Doom avanza mientras mezcla el servicio aislado

    python -B -m tools audio_pair --live-game --stream-check --game-flow

Nueva variante SMP: la orden de pistola vuelve al motor sin detenerlo.
El consumidor Rust de CPL3, con CR3 propio, publica el PCM al mismo
tiempo. El banco coteja tres instantes: envio, primeros bloques con el
motor ya avanzado y cierre con otro avance de cuadros. Se comprueba que
el productor y el mezclador no comparten pilas, mapas ni sus buffers
privados, que el PCM coincide con el oraculo y que su prestamo se
retira al terminar. Se envia una sola orden; mantener una tecla
presionada no sobreescribe ese recibo.

[Recibo](../../Reports/amd-audio-isolated-flow.json). Es cadencia
sintetica, sin HPET del juego, sin ventana, y sin dispositivo AC97.
El control anterior con Doom detenido permanece separado. Todavia falta
conectar este servicio al dispositivo en el perfil jugable y probar su
reinicio independiente.

## Salida AC97 y reinicio del mezclador SMP en el mismo arranque

    python -B -m tools audio_pair --live-game --stream-check --game-flow --ac97-device
    python -B -m tools audio_pair --live-game --stream-check --game-flow --ac97-device --restart-device-service

Doom publica una orden desde AP2; el mezclador Rust en AP4 llena su
arena PCM, que no es accesible desde Doom. El AC97 de Q35 recibe esa
misma arena por AMD-Vi, de solo lectura y sin inyectar PCM desde QMP
o Windows. La salida finita usa sondeo acotado de DCH en el AP de
audio, no la ruta de IRQ del banco interactivo. Doom sigue generando
cuadros antes, durante y despues del DMA. Se comparan los 24960
cuadros estereo con la referencia y el WAV del dispositivo.

La variante de reinicio espera DCH, corta Bus Master y confirma el
acuse de invalidacion antes de recrear solo el marco CPL3 del
mezclador. Limpia su pila, restaura el estado inicial de punto
flotante y vuelve a su entrada sin reiniciar Doom ni compartir CR3
con el productor. La nueva instancia rechaza el permiso anterior.
Doom envia otra orden con una intensidad menor para distinguir la
voz nueva en el WAV. El segundo DMA usa otro rango IOVA y ambos
permisos se retiran. No se reenvia la voz antigua.

[Salida directa](../../Reports/amd-audio-isolated-ac97.json) y
[reinicio](../../Reports/amd-audio-isolated-ac97-restart.json).
Este es un banco SMP sin ventana y con entrada guionizada. No es aun
el perfil interactivo USB, no mide rendimiento y no inyecta una
caida abrupta en medio de DMA: reinicia el servicio entre dos lotes.
