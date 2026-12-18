# Aplicaciones con superficies revocables

El perfil `apps` usa Q35 TCG con un BSP, xHCI directo, AMD-Vi y salida
800x600. Arranca con `python -B -m tools apps_bench --show`. Para repetir
los ocho arranques sin visor, omitir `--show`. Con `--review` se cotejan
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

## Autoridad

El driver original de [live](ESCRITORIO-USB.md) alimenta al compositor
mediante el buzon existente. [Spaces](../../ring3/desktop/spaces.rs)
mantiene el foco y los handles. [El compositor](../../ring3/desktop/instances.rs)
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

## Coste y semaforos

| Reserva | Coste y motivo |
| --- | --- |
| Ring 0 | 8176 B NASM, de ellos 4096 criticos. 16 B auxiliares libres. 56 KiB de datos |
| Ring 3 | 6440 B de driver y 5692 B de gestor y aplicaciones, con constantes |
| Pila del gestor | 528 B de profundidad medida, 296 B libres sobre la fila |
| Instancias | 9 por 8 KiB, mitad pila y estado, mitad superficie |
| Imagen | ELF de 136168 B. Reserva de 168 KiB frente a 92 KiB en live |
| Video aparte | 1920000 B visibles en 469 paginas de supervisor |

El aumento de 76 KiB corresponde a 18 paginas privadas y una RX de usuario.
La puerta ocupa 477 B. Reutiliza las PT y el espacio de estado de Ring 0.
Un clic que modifica la aplicacion vuelve a enviar las 600 filas.

- Verde QEMU para [ocho casos](../../Reports/apps.json), dos compilaciones
  iguales, 28 mutaciones, 164 mensajes y 66 presentaciones. El oraculo
  externo coteja los 160 por 160 pixeles de 27 regiones. Comprueba vecinos,
  9 bajas, borrado de 8192 B por baja y 9 reutilizaciones. Dos paradas
  instrumentadas cotejan las 512 PTE del trabajador y del compositor.
  Tambien se verifica el rechazo de pitch, acceso a video, lectura de DMA,
  respuesta ajena y bucle sin llamadas. Los controles solo se ejecutan
  en copias temporales del banco.
- Amarillo para rendimiento. El recorrido con QMP y capturas gasto
  2.2344 s de CPU del proceso QEMU en 3.218 s de pared. El reposo
  observo 42 ticks en aproximadamente 250 ms. Sin medida de watts ni
  temperatura. Los numeros incluyen emulacion y no estiman coste fisico.
  La entrega de una superficie es por turno. La pantalla completa aun
  puede mezclar filas de cuadros distintos.
- Rojo para metal, congelacion v1.0 y carga de terceros. El siguiente
  paso es limitar el repintado a filas afectadas y ensayar presentacion
  atomica antes de aumentar la resolucion o admitir binarios externos.

Ver [contrato](../../kernel/apps/contract.json), [sitios](../../kernel/apps/sites.json),
[Pixel](../../Reports/apps-pixel.png) y [Barras](../../Reports/apps-bars.png).
