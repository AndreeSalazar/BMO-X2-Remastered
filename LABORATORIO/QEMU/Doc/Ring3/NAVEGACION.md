# De la tecla al escritorio

La variante workspaces deriva de unified 0.1. Demuestra que una politica
de interfaz puede cambiar en el lector Rust sin ampliar la ABI. Se ejecuta
en Q35, un BSP, AMD-Vi, xHCI e INTx. No instala nada en el Ryzen.

## Recorrido

1. El teclado virtual envia informes al driver USB. El gestor entrega
   las palabras al trabajador autorizado y valida respuesta y secuencia.
2. [Navigation](../../ring3/desktop/navigation.rs) recibe solo la respuesta
   validada. Distingue Super izquierda y derecha. El flanco de pulsacion
   del teclado numerico elige 1 Inicio, 2 Cabina o 3 Sistema. Ignora la
   fila superior, otras clases y repeticiones. Al retirar el teclado, el
   driver sintetiza liberaciones. Una sesion nueva limpia los modificadores.
3. La seleccion se guarda en el lector. El testigo privado en 0x4020a8
   lleva pagina desde cero y contador saturado de cambios. Solo QMP lo
   observa en el banco. No es permiso, direccion de intercambio ni parte
   de la ABI. El diario de palabras empieza en 0x402100.
4. El [banco](../../tools/desktop/workspace_bench.py) lee cada entrada en
   reposo, comprueba el evento HID exacto y los contadores de los dos
   servicios. En el anfitrion [reproduce](../../tools/desktop/workspaces.rs)
   las mismas palabras y compara el RGB completo con las referencias de
   Cabina, Sistema e Inicio. Comprueba tambien repeticion, tecla previa a
   Super, clase incorrecta y limpieza de sesion.

## Semaforos y coste

| Carril | Evidencia y limite |
|---|---|
| Verde QEMU | 20 eventos tras la secuencia base, tres cambios, desconexion con Super pulsada, reconexion y regreso a HLT. El acceso del lector a DMA termina en KPZ y la rama compartida en KP!. |
| Verde host | Tres cuadros de 800 x 600 iguales a los del [compositor](../../Reports/desktop-host.json). |
| Amarillo | Rendimiento real, CPU por modulo, pico de pila, energia y temperatura sin medir. El reloj del banco incluye QMP, espera e inspeccion. |
| Rojo | No usar como escritorio interactivo integrado ni instalar en metal. No hay prestamo de pantalla al lector. |

El lector pasa de 2208 a 2376 B. El driver conserva 6440 B. El mapa de
reanudacion consume 24 B adicionales y deja 344 B libres en la pagina
de estado. Reserva sin cambios de 120 KiB, incluidos 68 KiB de datos
Ring 0 y 8164 B de codigo NASM en dos paginas. De ese codigo, 4090 B
son criticos. No se crea otro hilo ni se amplia la superficie de llamadas.

En esta corrida con NASM 3.02, rustc 1.99.1 y QEMU 11.1.0 TCG,
la secuencia de navegacion duro 0.289382 s de pared y 0.1406 s de CPU
del emulador. Se contaron 26 interrupciones adicionales y 28 palabras
enviadas y recibidas en total, incluidas las ocho iniciales. El banco
usa un contador de alta resolucion para evitar redondear a cero los
intervalos cortos.

En [el informe](../../Reports/workspaces.json), idle y reader_words
pertenecen a la prueba de entrada inicial. navigation mide el tramo
posterior, con tiempos del proceso QEMU y muestras QMP en ms. sent y
received de ese tramo son totales acumulados. irq_delta puede incluir
varias interrupciones por cambio de puerto. Las entregas por trabajador
se leen al final. No convertir estas cifras en latencia fisica o FPS.

## Reproducir y avanzar

Ejecutar `python -B -m tools workspace_bench` para dos enlaces y tres
arranques. Con `--review` se verifica la evidencia y se vuelve a renderizar
en host. Con `--record` se sustituye el informe tras superar las pruebas.
El [contrato](../../kernel/unified/workspaces.json) hereda modulos, limites,
fuentes y operaciones de unified. Declara las cuatro huellas que cambian
por operandos derivados y la huella de todos los sitios regenerados.

El perfil [live](ESCRITORIO-USB.md) ya conecta teclado y compositor en
Q35 directo. Sus nueve espacios y paneles F2/F3 sustituyen el esquema de
tres vistas solo en ese perfil. Para el perfil con puente sigue pendiente
conectar el lector con un compositor persistente
por un canal acotado. Definir entrega de la ultima pagina, cancelacion,
reapertura sin teclas heredadas y reposo sin redibujar. Despues se debe
capturar cada cambio dentro de la misma maquina virtual, integrar cursor
y foco y ensayar una aplicacion con superficie, reloj e input. La reserva
conjunta exige medir primero. La [salida visual](ESCRITORIO-QEMU.md) sigue
en otro ELF.
