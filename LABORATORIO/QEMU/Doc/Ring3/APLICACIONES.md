# Aplicaciones con superficies revocables

El perfil `apps` usa Q35 TCG con un BSP, xHCI directo, AMD-Vi y salida
800x600. Arranca con `python -B -m tools apps_bench --show`. Para repetir
los diez arranques sin visor, omitir `--show`. Con `--review` se cotejan
las evidencias guardadas y con `--record` se renuevan tras validar.

## Uso

| Accion | Resultado |
| --- | --- |
| Super + teclado numerico 1..9 o clic inferior | Recuperar el espacio y su foco |
| F4 | Abrir Pixel y alternar celdas con el boton izquierdo |
| F5 | Abrir Barras y fijar la altura con el boton izquierdo |
| F6 | Revocar y limpiar la instancia activa |
| F2, F3, Esc | Cabina, Sistema y regreso a la aplicacion |

F4 y F5 reemplazan la instancia anterior. Con un panel abierto, cerrar
primero el panel. El gesto que cambia el foco no edita el nuevo espacio.
Cada instancia conserva su contenido al cambiar de escritorio. Las dos
aplicaciones estan compiladas en la imagen Rust y comparten codigo RX.
Hay nueve pares privados y un turno de ejecucion a la vez. No hay carga
de ejecutables externos, ventanas libres ni ejecucion paralela.

## Demo de recuperacion

`python -B -m tools apps_bench --recovery-demo` lanza un solo invitado
Q35. Pixel conserva su celda modificada y su handle al vencer el plazo
de Barras en otro espacio. El banco exige que las paginas privadas de
Barras queden en cero, que su handle anterior sea rechazado durante la
reapertura, y que la generacion nueva responda a un clic.

Solo la variante Rust de ensayo fuerza el plazo de la primera instancia
de Barras al recibir un clic. El banco vuelve a generar su mapa de
retorno, comprueba los mismos limites de NASM y compara el codigo
privilegiado salvo el limite RX del lector. El ELF del escritorio normal
no cambia. El informe y tres capturas quedan en `build/host`. No hay
binarios externos ni prueba de que dos aplicaciones ejecuten en paralelo.

## Autoridad

El driver original de [live](ESCRITORIO-USB.md) alimenta al compositor
mediante el buzon existente. [Spaces](../../ring3/desktop/workspace/spaces.rs)
mantiene el foco y los handles. [El compositor](../../ring3/desktop/workspace/instances.rs)
acepta clics en el rectangulo semiabierto de (320,184) a (480,344),
convierte la posicion local a una celda y envia un entero. Solo la
aplicacion escribe su hoja XRGB de 32 por 32. Tras la respuesta el gestor
amplia cada muestra a 5 por 5, recorta a 24 bits, superpone los paneles y
el cursor y presenta por filas. El kernel desconoce las coordenadas de
la aplicacion, el color, las teclas y la identidad del programa.

| Solicitante | INVOKE | Efecto permitido |
| --- | --- | --- |
| Gestor con RX vivo | RX + 43 + indice, op 1, dato 0 | Crear si la ranura esta libre y queda generacion |
| Gestor | handle, op 1, comando | Ceder el turno hasta respuesta, fallo o plazo HPET |
| Aplicacion en turno | handle + 16, op 1, resultado | Responder a su gestor |
| Gestor | handle, op 2, dato 0 | Retirar el par y borrar su contenido |
| Gestor | RX + 4, op 8, fila | Copiar 3200 bytes desde su fila privada |

La [puerta NASM](../../kernel/apps/gate.inc) comprueba dueno, operacion y
los 64 bits del handle. El indice vive entre 0 y 8. El handle contiene
la generacion en los bits 16..31 y 16 + indice en el byte bajo.
Al agotar 65535 generaciones se deniega la siguiente alta. La posesion
del turno es obligatoria incluso si se conoce el numero de otra ranura.
La autoridad de creacion reside en el compositor de este perfil.

La aplicacion entra con FX limpio y solo cuatro hojas de usuario.
Las dos RX son comunes, 0x402000 es su pila privada RW/NX y 0x404000
su superficie RW/NX. El gestor recupera su propia pila y su FX y ve
el ultimo prestamo en solo lectura NX. Cambiar a un espacio vacio puede
conservar ese ultimo mapa en el gestor, sin dibujarlo. Una aplicacion
nunca recibe el mapa de otra. El cambio de PT recarga CR3. El driver
solo recibe sus hojas y el unico marco DMA queda fuera del conjunto.
En fallo de pagina, respuesta ajena o plazo agotado se retiran los
mapas de la instancia, se purga la traduccion y se limpian las dos
paginas antes de regresar. El cierre del canal retira todo el conjunto.

## Repintado por regiones

El [plan en Rust](../../ring3/desktop/surface/damage.rs) toma como unidad una
fila de 800 pixeles. El contrato de salida de NASM admite una fila por
INVOKE. Cada plan emite hasta dos bandas ordenadas sin repetir filas.
El trabajador comunica un bit por fila local modificada. El gestor escala
el intervalo entre el primer y ultimo bit a filas de la pantalla. Cuando
la mascara incluye bits altos se redibuja toda la superficie. Las pruebas
de Pixel y Barras usan aplicaciones integradas que informan de sus cambios.
No se confia en esa informacion para autorizar direcciones de escritura.

| Operacion | Filas enviadas en el ensayo |
| --- | ---: |
| Entrada o nueva sesion | 600 |
| Cambio de escritorio con el cursor a media altura | 515 |
| Cambio de escritorio con distinto panel y el cursor a media altura | 546 |
| Abrir o retirar una instancia | 220 |
| Abrir o cerrar Cabina o Sistema | 222 |
| Cambiar una celda Pixel | 20 |
| Aumentar una barra de 9 a 21 muestras | 60 |
| Repetir la misma altura o cerrar una ranura vacia | 0 |
| Mover el cursor en horizontal | 16 como maximo |

El recorrido de 164 mensajes del [perfil anterior](../../Reports/apps-baseline.json)
se midio antes de editar Rust. Cada registro contiene evento, filas y
SHA-256 de los pixeles RGB de 800 por 600. El banco compara 62 cuadros
y vuelve a capturar los cuatro clics sin cambio. El caso adicional de
Barras usa otra VM y queda fuera del total. Sobre el mismo recorrido se
pasa de 34344 a 16560 llamadas de copia, de 109900800 a 52992000 bytes.
El ahorro de 56908800 bytes mide trafico de filas. La reserva no cambia.
En el binario supervisor solo cambia el inmediato que limita el retorno
al texto del lector, de 5179 a 6067. El banco coteja ambas zonas RX
tras normalizar ese operando.

## Cuando esta listo un cuadro

El gestor marca el bit 31 de la palabra alineada en 0x402010 antes de
enviar la primera fila. Tras la ultima respuesta correcta actualiza
filas, posicion y finalmente la palabra con Release. Los 32 bits altos
son el contador local de cuadros de la sesion. El banco lee el testigo
en reposo. La sonda que rechaza la fila 300 observa la mitad superior
dibujada, el resto sin escribir y la marca pendiente incluso tras el
reintento. Los pixeles ya enviados pueden ser visibles.

La [pareja de buffers Rust](../../ring3/desktop/surface/swap.rs) se compila
tambien para x86_64-unknown-none y se ejecuta solo en el anfitrion.
Prepara el reverso sin modificar el frente y confirma por serial local
con un intercambio de referencias bajo prestamo exclusivo. El nuevo
reverso recupera las filas divergentes antes de otro dibujo. Se prueba
fallo a media copia, cancelacion, confirmacion antigua o duplicada y
rechazo de un segundo pendiente. El primer uso sincroniza las 600 filas.
Las dos superficies suman 3840000 bytes de pixeles en el anfitrion.
Integrarlas con un dispositivo exige saber cuando termina de leer el
frente anterior y cuando acepta el siguiente.

Ver el [plan de presentacion](PRESENTACION.md) para los hitos Desktop,
el cambio de frente y los criterios para ensayar una tercera superficie.

## Coste y semaforos

| Reserva | Coste y motivo |
| --- | --- |
| Ring 0 | 8176 B NASM, de ellos 4096 criticos. 16 B auxiliares libres. 56 KiB de datos |
| Ring 3 | 6440 B de driver y 6580 B de gestor y aplicaciones, con constantes |
| Pila del gestor | 560 B de profundidad medida, 264 B libres sobre la fila |
| Instancias | 9 por 8 KiB, mitad pila y estado, mitad superficie |
| Imagen | ELF de 136168 B. Reserva de 168 KiB frente a 92 KiB en live |
| Video aparte | 1920000 B visibles en 469 paginas de supervisor |

El aumento de 76 KiB corresponde a 18 paginas privadas y una RX de usuario.
La puerta ocupa 477 B. Reutiliza las PT y el espacio de estado de Ring 0.

- Verde QEMU para [diez casos](../../Reports/apps.json), dos compilaciones
  iguales, 28 mutaciones, 164 mensajes y 62 presentaciones. El oraculo
  externo coteja los 160 por 160 pixeles de 27 regiones. Comprueba vecinos,
  9 bajas, borrado de 8192 B por baja y 9 reutilizaciones. Dos paradas
  instrumentadas cotejan las 512 PTE del trabajador y del compositor.
  Tambien se verifica el rechazo de pitch, acceso a video, lectura de DMA,
  respuesta ajena y bucle sin llamadas. Los controles solo se ejecutan
  en copias temporales del banco.
- Amarillo para rendimiento. El recorrido con QMP y capturas gasto
  2.0938 s de CPU del proceso QEMU en 3.234 s de pared. La referencia
  registro 2.5937 s de CPU en 3.953 s de pared. Cada dato corresponde a
  una ejecucion. El reposo observo 18 ticks en unos 250 ms. Sin medida de watts ni
  temperatura. Los numeros incluyen emulacion y no estiman coste fisico.
  La entrega de una superficie es por turno. La pantalla completa aun
  puede mezclar filas de cuadros distintos.
- Rojo para metal, congelacion v1.0 y carga de terceros. El siguiente
  paso es ensayar un cambio de buffer confirmado por el dispositivo
  antes de aumentar la resolucion o admitir binarios externos.

Ver [contrato](../../kernel/apps/contract.json), [sitios](../../kernel/apps/sites.json),
[Pixel](../../Reports/apps-pixel.png) y [Barras](../../Reports/apps-bars.png).
