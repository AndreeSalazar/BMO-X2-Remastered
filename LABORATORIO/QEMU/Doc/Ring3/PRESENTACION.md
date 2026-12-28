# Presentacion del escritorio y de los juegos

Propuesta para BMO-X2_R. Los hitos Desktop son independientes de la
version de Ring 0. No son etiquetas de Git ni autorizaciones de memoria.

| Hito propuesto | Alcance | Evidencia |
| --- | --- | --- |
| Desktop v0.1 | Compositor, teclado, raton y nueve espacios | [QEMU](../../Reports/live.json) |
| Desktop v0.2 | Aplicaciones integradas, prestamo revocable y repintado por regiones | [QEMU](../../Reports/apps.json) |
| Desktop v0.3 | Dos superficies y cambio de frente confirmado por una salida virtual | [Intercambio local en host](../../ring3/desktop/surface/swap.rs), pendiente en el dispositivo |
| Desktop v0.4 | Presentacion sin copia final, ritmo de cuadros y control de latencia | Diseno |
| Desktop v0.5 | [Primer juego por CPU](PRIMER-JUEGO.md) con entrada, tiempo y foco | Diseno |

La [prueba A/B/C del contrato de video](CONTRATOS-REUTILIZABLES.md#prioridad-1-cuadros-completos)
separa publicar, rechazar y reutilizar una superficie.

## Del repintado al cambio de frente

Hoy [apps](APLICACIONES.md) entrega filas de 3200 bytes. En la referencia
de 164 mensajes, el repintado parcial redujo las copias de 34344 a 16560
filas. La prueba que falla en la fila 300 deja medio cuadro visible.
Confirmar que Rust termino de enviar las filas y cambiar el cuadro que
lee la pantalla son dos operaciones distintas.

Para v0.3, elegir una salida virtual capaz de seleccionar otra superficie
y avisar cuando se pueda reutilizar la anterior. Comprobar sus capacidades
antes de reservar memoria. Mantener el camino por filas si faltan esas
garantias. El framebuffer de arranque por si solo no las proporciona.

1. Rust en Ring 3 despierta por entrada, cambios, plazo o confirmacion.
   Si no hay trabajo pendiente, usar WAIT. No dibujar por cada refresco
   de un escritorio inmovil.
2. Obtener una superficie libre por handle y generacion. Acumular todas
   las regiones modificadas desde la ultima vez que esa superficie
   represento un cuadro valido. Si se pierde el historial, redibujarla
   completa. Con tres superficies puede faltar mas de un cuadro.
3. Terminar el dibujo antes de ofrecer el cuadro. El controlador de
   Ring 3 pide el cambio de frente (page flip) en un limite de refresco.
   Registrar por separado dibujo completo, presentacion y liberacion
   del frente anterior. Una solicitud aceptada puede seguir pendiente.
4. El controlador confirma la liberacion mediante una senal de finalizacion
   (fence) o evento equivalente. Hasta entonces nadie vuelve a escribir
   en esa superficie. Ante perdida de confirmacion, aislarla hasta que
   se demuestre que el dispositivo dejo de leerla. Rechazar avisos de
   una generacion retirada incluso tras cancelar o reiniciar.

Para v0.4, exigir evidencia de que la salida lee directamente el buffer
compuesto. Zero-copy se refiere a la copia final evitada. Medir aparte
el dibujo, la composicion y cualquier reparacion entre superficies.
Un cambio de referencia en Rust no prueba lo que hace el dispositivo.
La idea tomada del streaming es limitar el trabajo atrasado, regular el
ritmo y priorizar cuadros recientes. La pantalla local no necesita
codificar ni transmitir video.

Mantener el contrato de recursos de Ring 0 en NASM con WAIT e INVOKE.
La seleccion de buffers, formato, foco, ritmo y descarte corresponde al
compositor y al controlador de Ring 3. [VERRANO](VERRANO.md) podra usar
el mismo contrato cuando exista una ruta GPU verificada.

## Dos o tres superficies

Empezar con dos para el escritorio. Una es visible y otra recibe el
dibujo. Si la segunda ya espera presentacion, el productor puede tener
que esperar. Una tercera permite preparar otro cuadro durante esa espera.
Si el coste dominante es dibujar o la escena permanece quieta, esa
reserva extra puede quedar ociosa.

Separar capacidad de memoria y politica de cola. Para un juego interactivo
ensayar tres superficies y como maximo un cuadro listo pendiente.

| Politica | Cuando otro cuadro termina antes del refresco | Coste que medir |
| --- | --- | --- |
| FIFO acotada | Conservar el orden y bloquear al productor al llenar la cola | Tiempo esperando y antiguedad del cuadro |
| Mailbox | Sustituir el pendiente por el completo mas reciente si la salida lo admite | Trabajo descartado, uso de CPU y GPU |

No sustituir una imagen que el dispositivo ya esta leyendo. Descartar
una presentacion tampoco descarta eventos de entrada ni la simulacion.
A 60 Hz, un cuadro adicional que espera un refresco completo suma unos
16,67 ms. Reservar una tercera superficie no obliga a encolarlo.
Ver [modos de presentacion de Khronos](https://docs.vulkan.org/refpages/latest/refpages/source/VkPresentModeKHR.html)
y [eleccion del numero de imagenes](https://docs.vulkan.org/samples/latest/samples/performance/swapchain_images/README.html)
como referencias de comportamiento. Vulkan no es una dependencia de este plan.

## Memoria y prueba de aceptacion

MiB de pixeles XRGB8888 por salida, con filas contiguas y sin relleno.
Multiplicar ancho por alto por cuatro bytes y por cantidad de imagenes.
Contabilizar el paso real, alineacion, mapas y sincronizacion aparte.
Los nueve espacios comparten la salida. No multiplicar estos totales por
nueve. Las superficies privadas de cada aplicacion se miden por separado.

| Resolucion | Doble | Triple | Adicional |
| --- | ---: | ---: | ---: |
| 800 x 600 | 3,66 | 5,49 | 1,83 |
| 1280 x 720 | 7,03 | 10,55 | 3,52 |
| 1920 x 1080 | 15,82 | 23,73 | 7,91 |
| 2560 x 1440 | 28,13 | 42,19 | 14,06 |
| 3840 x 2160 | 63,28 | 94,92 | 31,64 |

- Verde en QEMU para regiones y RGB de v0.2. Verde en host para dos
  buffers de 800 x 600, 3840000 bytes. El triple requeriria 5760000
  bytes de pixeles. Este plan no reserva ninguno en el invitado.
- Amarillo para el tercer buffer. Repetir el mismo recorrido con igual
  resolucion, frecuencia y carga. Medir tiempo sin buffer libre, cuadros
  tardios y descartados, p95 y p99 de latencia desde entrada hasta
  presentacion, RAM, CPU y GPU. Mantenerlo solo si reduce esperas o
  cuadros tardios sin exceder las cuotas de memoria y latencia fijadas
  antes del ensayo. Sin sensores, registrar vatios y temperatura como
  desconocidos.
- Rojo para reutilizar superficies sin liberacion, publicar un cuadro
  incompleto o afirmar zero-copy sin medir la ruta. Probar cancelacion,
  avisos tardios y duplicados, perdida de foco y tres cuadros con cambios
  disjuntos. Comparar cada salida con un dibujo completo.
