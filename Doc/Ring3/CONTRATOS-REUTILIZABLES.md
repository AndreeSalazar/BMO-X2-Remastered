# Contratos reutilizables de Ring 3

Diseno de trabajo para BMO-X2_R. Doom es el primer cliente, no quien define
el ABI general. El adaptador traduce sus formatos; reloj, entrada, video y
recursos conservan reglas comunes para cualquier app. No se proponen
syscalls nuevas ni cambios al binario de Ring 0. Los nombres de estado
de esta nota describen resultados; no fijan numeros ni firmas del ABI.

## Punto de entrada: reutilizar la puerta de Ring 0

Decision de diseno: el "hueco" es una concesion acotada para un objeto de
un perfil, no una puerta nueva ni un permiso general. La frontera sigue
siendo [WAIT (0) e INVOKE (1)](../ABI.md#una-instruccion-dos-servicios),
con la [regla de admision](../INVOKE.md). Ring 0 resuelve la concesion
contra el contexto supervisor, comprueba tipo, generacion, derecho,
operacion y argumentos, y deniega antes de tocar el estado. Un nombre o
version de contrato en el paquete no otorga autoridad. Ring 3 interpreta
el contrato, aplica foco y cuotas de app y controla la politica de uso.

| Contrato | Base que se puede reutilizar | Integracion pendiente |
| --- | --- | --- |
| Espera y mensajes | En el [perfil de servicios](SERVICIOS.md#puerta), INVOKE entrega una palabra y WAIT cede al destinatario; otros perfiles ya ensayan espera con plazo. | Conectar un proveedor monotono al runtime. Poder esperar con plazo no prueba que la app pueda consultar la hora monotona. |
| Teclado | El [escritorio USB](ESCRITORIO-USB.md#del-dispositivo-al-pixel) lee eventos por su canal. | Ring 3 enruta segun foco; Doom no recibe el handle del dispositivo. |
| Video | El perfil live permite publicar filas solo al lector autorizado. | Componer cuadros completos fuera del frente visible. Si la salida solo copia filas, no contar eso como A/B/C atomico; hace falta confirmar un cambio de frente real. |
| Archivos | Prestamo R/NX de un objeto identificado, como el WAD. | El permiso de lectura no habilita el SSD ni persistencia. |

**Antes de agregar una operacion a Ring 0:** reproducir en QEMU que el
mecanismo existente no basta, incluso con el proveedor en Ring 3.
Especificar un solo objeto y derecho minimo, su retirada y su coste
sobre el binario enlazado. Probar tanto el uso correcto como token
ausente, ajeno o retirado, operacion no admitida y argumento fuera de
rango. En cada rechazo comprobar que el objeto conserva su estado.
No copiar los numeros de operacion de un perfil a otro. Hasta tener esa
evidencia, no se reserva selector, slot ni bytes del kernel.

## Prioridad 1: cuadros completos

- **Quien puede publicar:** el titular de la superficie y su generacion
  vigente. El compositor valida formato, dimensiones, paso de fila y
  longitud dentro del prestamo antes de leer. Para Doom, el adaptador usa
  XRGB8888 de 640 x 400, 1024000 bytes contiguos.
- **Cuando se puede reutilizar:** en el primer backend, una llamada
  sincrona devuelve exito solo tras consumir o copiar el cuadro completo.
  Al volver no conserva el puntero de la app. Con entrega asincrona, aceptar
  una solicitud no implica que se haya mostrado ni que se pueda reutilizar
  la superficie: confirmar liberacion aparte, con su misma generacion.
- **Si no se puede publicar:** por falta de cupo, formato invalido o
  generacion retirada, no se mezcla el cuadro nuevo con el visible. Se
  conserva el ultimo valido; el productor puede seguir sin encolar trabajo
  ilimitado. Si no se sabe si un dispositivo sigue leyendo, no se recicla el
  prestamo. Este contrato no promete atomicidad en una salida por filas.
- **Aceptacion con compositor real:** mostrar A y medir su huella RGB;
  ocupar el destino y rechazar B; verificar que la imagen sigue siendo A
  pixel por pixel. Liberar el destino, publicar C y confirmar su huella.
  Reutilizar el bufer origen tras la confirmacion y comprobar que C sigue
  intacto. Tras reabrir, rechazar una confirmacion de la generacion anterior.
- **Evidencia actual:** `python -B -m tools doom_surface` ejecuta en CPL3
  [el contrato Rust](../../ring3/desktop/surface/present_contract.rs). Compone A,
  rechaza B por destino ocupado, verifica A entero antes de aceptar C y
  rechaza generacion anterior, dimensiones incompatibles y secuencia
  repetida. QEMU captura los 480000 pixeles al final de cada uno de tres
  arranques de display: A y despues de B son identicos, C coincide con un
  cuadro Doom producido antes en el host. El banco host tambien comprueba
  que modificar el origen consumido no altera el destino. Preparar ese
  cuadro con `python -B -m tools doom_host --memory-wad` si no existe.
  Con `--c-callback`, el mismo banco enlaza `DG_DrawFrame` de
  DoomGeneric en C y lo hace llamar al proveedor Rust. Un puntero
  distinto del prestado se rechaza antes de leerlo. El banco comprueba
  tambien el contador de descartes del callback y compara los mismos
  tres RGB que el cliente Rust. El puente se mantiene en el banco:
  el contexto vive solo durante la llamada sincrona y no cruza procesos.
  El banco persistente `python -B -m tools live_surface` usa la misma
  regla de admision, teclado USB real del invitado y la salida por filas
  de BMO en una sola sesion QEMU. Presenta el escritorio A, F6 fuerza
  ocupado antes de la primera fila y F7 acepta C (Cabina). La captura
  despues de B es identica a A; la de C coincide con el oraculo de
  escritorio y el recibo sale despues de 600 filas. El banco comprueba
  que el lector vuelve a WAIT y que el perfil normal no cambia.
  En la variante solo varia el inmediato que acota el nuevo lector
  dentro del codigo RX supervisor; no hay syscall nueva ni cambios
  a las fuentes de Ring 0. Aun falta una [salida con cambio de frente
  confirmado](PRESENTACION.md) y conectar Doom a esta sesion. La
  confirmacion de ultima fila no es un page flip atomico.

## Prestamo entre app y compositor por INVOKE (QEMU)

`python -B -m tools surface_ipc` arranca una variante del
[perfil apps](APLICACIONES.md). El compositor pide a la aplicacion
ofrecer un cuadro; la app responde con una secuencia escalar. Los
pixeles van en la pagina prestada, no en el argumento de la llamada.
El banco usa una superficie de 8 x 8 XRGB (256 B) y la escala a 160 x 160.
Los comandos OFFER, DRAW y CONSUMED son datos del protocolo en Ring 3,
no nuevas operaciones de la puerta supervisora.

1. F4 pide A. Un segundo DRAW y una confirmacion de otra secuencia se
   rechazan mientras el origen esta pendiente. El compositor copia a
   memoria privada y luego confirma CONSUMED. La app reusa el origen
   con otro color antes del primer scanline; la salida conserva la copia.
2. F5 trae la oferta B. Se fuerza ocupado antes de autorizar dibujo.
   El banco exige el mismo estado de presentacion y el mismo RGB que A.
3. F7 acepta C y repite consumo y reutilizacion del prestamo. F6 retira
   el handle y pone las dos paginas privadas en cero. Al reabrir con F4,
   la confirmacion que usa el handle retirado se deniega; la nueva app
   tambien rechaza una confirmacion sin cuadro pendiente.

Las capturas y el informe se guardan bajo la carpeta indicada por el
banco. Se verifican el prestamo R/NX del gestor, ausencia del marco en
la tabla del driver, vaciado del turno y retorno al buzon de entrada.
Es un intercambio sincrono solicitado por el compositor, no un canal
autonomo de eventos. El escritorio normal no cambia. No equivale a
cargar Doom, prestar un cuadro de 640 x 400 ni cambiar de frente
atomicamente.

### Escala a 640 x 400 sin cambiar la puerta

`python -B -m tools surface_rows` hace que una app de prueba genere un
cuadro sintetico XRGB de 640 x 400. El prestamo sigue siendo una pagina
de 4096 B. La app entrega una fila fuente de 2560 B; el compositor
la escala y copia a su fila privada de 3200 B antes de confirmar
CONSUMED. La app reutiliza el origen y el compositor publica una o
dos filas destino desde su copia. Se verifican los 480000 pixeles del
destino de 800 x 600, A intacto cuando B se deniega antes de dibujar
y C completo.

Cada cuadro requiere 801 turnos al trabajador (1 oferta, 400 filas y
400 confirmaciones) y 600 llamadas al scanline. El informe incluye
tiempo de reloj del anfitrion desde el evento QMP hasta el reposo,
incluidos USB y QMP. Es una muestra de costo del banco, no FPS ni
rendimiento de metal. Una falla despues de la primera fila visible
no tiene garantia de conservar el cuadro anterior: no hay flip.

Esta ruta demuestra que el protocolo funciona a esa resolucion, no
que copiar por filas sea la solucion final para Doom. Comparar con un
prestamo completo de 1024000 B (250 paginas de 4096 B) y un solo acuse.
La vida del origen y la del cuadro visible siguen siendo distintas:
un prestamo mayor por si solo no sustituye una salida que confirme
cuando cambio de frente.

El banco `python -B -m tools surface_frame` prueba primero ese prestamo
completo entre dos procesos del **host**. La app escribe 250 paginas
compartidas y el consumidor las mapea solo para leer. Los mensajes
llevan secuencia y estado, no los pixeles. El consumidor toma una
copia completa antes de confirmar CONSUMED una vez; la app reusa las
250 paginas y la copia conserva el RGB. Verifica ocupado B, acuse de
otra secuencia, intento de reescribir antes del acuse y acuse repetido.
Las huellas RGB son las mismas del banco por filas. Los tiempos host
y QEMU no son una comparacion de rendimiento.

En el invitado se mantiene el perfil existente de una pagina por
instancia. Para un prestamo completo en QEMU falta una reserva de
marcos y sus permisos por contexto: RW/NX para la escritura, R/NX
durante la lectura, sin hojas para el driver; retirar ambas vistas,
invalidar traducciones y limpiar las 250 paginas antes de reusar el
objeto. El banco host no demuestra esa autoridad de Ring 0. Tampoco
resuelve la presentacion atomica. `surface_rows` guarda una captura
PNG de C junto al informe: es una imagen sintetica del invitado, no
una partida de Doom.

### Permisos del prestamo completo en el invitado

`python -B -m tools frame_lease` construye una variante experimental
del perfil [servicios Q35](SERVICIOS.md) dos veces. Opera en un BSP,
sin salida de video, USB o DMA. Usa un slot, una pila privada y las
250 paginas de pixels. Los cambios de NASM se generan en el banco;
el codigo fuente, el ELF normal y la ABI publica de servicios no se
modifican. La variante no se instala en metal.

El productor marca cada palabra del cuadro completo. El consumidor
comprueba las 256000 palabras y devuelve una confirmacion por cuadro
con INVOKE/WAIT existentes. En dos arranques de observacion se cotejan
todas las hojas de la tabla: productor RW/NX, consumidor R/NX y
guardas alrededor de la concesion. El arranque sin pausa usa dos
generaciones, deniega el handle anterior, comprueba el nuevo prestamo
en cero y termina sin hojas prestadas. Se coteja la limpieza de las
251 paginas (incluida la pila). El control de reserva insuficiente
debe parar antes de entrar a CPL3.

El perfil de prueba completo ocupa 3096 B criticos y 1725 B auxiliares
(4821 B RX), comparado con 3048 + 1725 B del perfil servicios. El banco
registra el hash enlazado y los casos. Esto verifica permisos y
consumo de un cuadro entero en QEMU, **no** el cambio de frente ni
Doom jugable. Falta llevar el compositor a esta ruta, o integrar el
prestamo en un perfil de escritorio con su propio presupuesto y
verificador.

## Reloj monotono y espera

- **Quien proporciona tiempo:** el servicio expone milisegundos monotonos
  de 64 bits; no se usa la hora civil ni se infiere el paso del tiempo de
  un evento de teclado. El adaptador Doom entrega los 32 bits bajos.
- **Como espera la app:** una espera positiva calcula un plazo acotado y
  cede ejecucion; cero no bloquea. Una notificacion no se confunde con
  haber alcanzado el plazo: si no cancela la espera, volver a esperar por
  el tiempo restante sin sondeo activo. Normalizar unidades en el
  proveedor, no en cada app.
- **Aceptacion:** cruzar el desborde de 32 bits; comprobar que el contador
  de 64 bits no retrocede. Inyectar un aviso antes del plazo, comprobar que
  otro servicio progresa durante la espera y distinguir aviso, vencimiento
  y cancelacion en la evidencia.
- **Evidencia actual:** el contador corto y la delegacion se probaron
  con reloj simulado; el bloqueo real se verifica al integrar el
  [contrato IPC](IPC.md).

## Teclado y foco

- **Quien recibe:** el gestor entrega transiciones de pulsacion y
  liberacion en orden, una vez por evento, a la sesion con foco. El
  adaptador mapea esas transiciones a los codigos de Doom. Los atajos del
  escritorio no se entregan al juego.
- **Si cambia la sesion:** al perder foco, desconectar o desbordar una cola
  que impida garantizar la secuencia, liberar teclas activas o emitir un
  estado explicito de reinicio equivalente. No mezclar eventos viejos con
  la generacion que recibe el nuevo foco; no sintetizar una pulsacion al
  volver.
- **Aceptacion:** mantener avance, cambiar de espacio con Super + 1,
  soltar fuera y volver: la app queda quieta hasta otra pulsacion. Repetir
  con desconexion y cola llena. La otra app no recibe la liberacion de una
  tecla que nunca recibio como pulsada.
- **Evidencia actual:** el [banco de Doom](PRIMER-JUEGO.md) consume
  pulsacion y liberacion simuladas. Foco y recuperacion deben pasar por el
  [gestor real del escritorio](ESCRITORIO-USB.md).

## Archivos prestados

- **Quien lee:** la app recibe un handle y una longitud, no el disco. El
  IWAD es de solo lectura. Escritura y persistencia requieren permisos
  separados sobre un espacio privado; no se deducen de poder leer.
- **Si falla:** una ruta no concedida, escritura al IWAD o rango invalido
  se rechazan sin modificar el contenido. Cerrar o revocar invalida el
  prestamo. Un futuro guardado no reemplaza la version vigente hasta
  completar la nueva.
- **Aceptacion:** leer MAP01, rechazar ruta ajena y modo escritura; al
  integrar un servicio de archivos, comprobar ademas el rechazo de
  una generacion retirada. Para persistencia futura, probar guardar,
  interrumpir un reemplazo y recuperar el ultimo guardado valido al
  reiniciar la misma imagen de QEMU.
- **Evidencia actual:** `python -B -m tools doom_iwad --stdio` prueba el
  WAD prestado en RAM. No existe un filesystem para Doom en este banco.

## Ficha para agregar otro contrato

| Campo | Que anotar |
| --- | --- |
| Cliente y proveedor | Quien pide, quien decide y quien conserva el recurso. |
| Concesion y limites | Handle, generacion, unidades, longitud, cuota y plazo aplicables. |
| Exito | Que efecto se ve y cuando se puede reutilizar el recurso. |
| Rechazo y baja | Que se conserva, que se limpia y que acuse tardio se ignora. |
| Evidencia | Comando, caso positivo, caso negativo y alcance: host, QEMU o metal. |

Para arrancar con una sola tarea: implementar y probar A/B/C sobre el
compositor de Ring 3. Mantener ese ensayo independiente de que Doom ya
sea jugable. No elevar un contrato a integrado por pasar un banco simulado.
