# Escritorio Rust en memoria de prueba

Para el cuadro completo en el invitado ver [Escritorio en QEMU](ESCRITORIO-QEMU.md).

**Estado host.** El [compositor](../../ring3/desktop/lib.rs) usa Rust
`no_std` y prohibe unsafe. El objeto para x86_64-unknown-none compila.
El banco ejecuta la misma fuente en el anfitrion. No hay entrega de
pantalla fisica, raton, teclado, aplicaciones ni gestor de ventanas.

![Inicio del escritorio en el banco](../../Reports/desktop-0.png)

[Cabina](../../Reports/desktop-1.png) y [Sistema](../../Reports/desktop-2.png)
son superficies de prueba. No muestran telemetria de la maquina.
El [paisaje](../../ring3/desktop/render/skyline.rs) se dibuja con aritmetica entera
y el [alfabeto](../../ring3/desktop/render/typeface.rs) usa una matriz propia.
La barra permanece fija al desplazar los espacios horizontalmente.

## Contrato del compositor

- Un solo prestamo mutable XRGB8888, 800 por 600 pixeles. El paso se
  mide en pixeles, nunca en bytes. Rechazar paso menor que 800,
  desborde de paso por altura o memoria insuficiente antes de escribir.
- Recortar coordenadas de cada capa. El prestamo no persiste al retornar.
  scroll_by satura entre 0 y 1600 y comunica si cambio la vista. El futuro
  servicio puede dormir con WAIT sin redibujar la misma posicion.
- El [banco](../../tools/desktop/preview.rs) usa siete pixeles de relleno
  por fila y dos testigos externos. Comprueba posiciones 0, 300, 800,
  1600 y retorno a 0, rechazo de pasos y tamanos invalidos, saturacion,
  identidad de la primera y ultima imagen y conservacion del relleno.

## Borrador y publicacion local

El [borrador](../../ring3/desktop/render/frame.rs) toma dos prestamos mutables
disjuntos. Comprueba ambos tamanos antes de dibujar. Publicar consume el
borrador y copia solo 800 pixeles por fila. Descartar antes de publicar
deja intacto el cuadro anterior. Ambas salidas limpian la zona de trabajo
al destruir el objeto. Esto no garantiza un borrado fisico tras una falta
ni una copia atomica frente al barrido del monitor.

El [banco local](../../Reports/desktop-host.json) cancela cinco borradores y
publica otros cinco. Confirma los 256 pixeles del icono en ambas sesiones
para cada posicion, 2560 palabras en total. Compara los cinco cuadros con
las huellas y tres PNG previos. Se mantienen los testigos y el relleno.

## Dibujo por regiones en el anfitrion

[render_block](../../ring3/desktop/render/region.rs) recibe el indice de bloque
y una sola pagina de 4096 B. Antes de tocarla exige exactamente 1024
pixeles y un indice de 0 a 474. El [control](../../tools/desktop/regions.rs)
contrasta cada fila visible con el cuadro completo, verifica los ceros
de los bordes y los testigos exteriores. Los cinco cuadros suman
2400000 pixeles comparados. El banco conserva el cuadro de referencia.
Dibujar una region no garantiza por si solo publicacion atomica.

## Canal de muestra en QEMU

El [cliente Rust](../../ring3/desktop/surface/transfer.rs) usa dos instancias
aisladas de amd_resident. La [muestra](../../ring3/desktop/surface/tile.rs)
toma un pixel de cada dos en ambos ejes del recuadro de 32 por 32 en
(18,8). Cada palabra lleva apertura en los 32 bits altos, indice de 8 bits
y color RGB de 24 bits. El receptor comprueba el valor esperado de cada
palabra. En sentido inverso entrega el complemento del indice para
comprobar orden. El resultado final es una suma de control de prueba,
sin autoridad y sin propiedades criptograficas.

El [banco](../../tools/desktop/tile_bench.py) calcula la referencia desde
el PNG. Verifica el doble enlace, los destinos, los locales de pila y
tres mutaciones rechazadas antes de ejecutar. La comprobacion del limite
RIP cambia con el tamano del cliente. El resto del codigo NASM conserva
los hashes del perfil residente. No hay punteros compartidos, pagina de
video, acceso GOP ni escritura de pixeles en el invitado.

| Seis arranques en el [informe](../../Reports/desktop-tile.json) | Resultado exigido |
|---|---|
| normal y repeticion | Cancelar tras 128 mensajes, descartar la suma parcial, cambiar papeles y completar 256 |
| clean | Completar las dos sesiones con sumas diferentes |
| early | Cancelar antes del primer pixel y completar la segunda |
| wrong_pixel | El receptor detecta el dato incorrecto, falla y no se reabre |
| bad_stack | Los dos marcos invalidos se retiran antes de consumir |

En cada reapertura, los dos procesos rechazan el canal y el cierre de la
sesion anterior. QMP verifica al final la limpieza de pilas, buzones y
permisos. Es una prueba del transporte de datos escalares. El protocolo
de un mensaje por pixel no sirve para publicar cuadros completos.

## Consumo por perfil

| Concepto | Medida y alcance |
|---|---|
| Compositor host | Objeto x86_64-unknown-none sin enlazar, 9667 B de texto y 1416 B de datos segun llvm-size |
| Dos cuadros | 3840000 B de pixeles. El banco reserva 1936808 B al frente y 1920008 B para el borrador con testigos. Ademas usa una copia de 1936800 B para comparar y buffers de E/S |
| Ring 0 Q35 | 5613 B de codigo, 3939 criticos. Datos 94208 B sin ampliacion. Mismo perfil de 12 CPU virtuales |
| Ring 3 Q35 | 788 B de codigo en una pagina RX compartida y dos pilas privadas RW NX, 12288 B en total. Marco de llamada de 80 B |
| CPU | 771 llamadas por instancia al completar la segunda sesion. El proceso QEMU acumulo 38.3594 s de CPU en seis arranques con firmware incluido |

**Verde** para descarte local y recuperacion del canal en sus respectivos
bancos. **Amarillo** para tiempos de cuadro, vatios, temperatura y SMT
fisico. QEMU advierte sobre la topologia del modelo AMD. **Rojo** para
entrega de video hasta verificar revocacion y aislamiento. El [prestamo de una pagina de RAM](SUPERFICIE.md) se prueba por separado en Q35.
La [05](../Metal/SONDA-05.md) queda pendiente de prueba fisica.

Reproducir con `python -B -m tools desktop_preview` y
`python -B -m tools tile_bench`. Usar `tile_bench --review` para
cotejar el informe sin arrancar QEMU. Reservar `--record` para renovar
evidencia revisada.
