# Escritorio Rust en memoria de prueba

**Estado host.** El [compositor](../../ring3/desktop/lib.rs) usa Rust
`no_std` y prohibe unsafe. El objeto para x86_64-unknown-none compila.
El banco ejecuta la misma fuente en el anfitrion. No hay entrega de
pantalla fisica, raton, teclado, aplicaciones ni gestor de ventanas.

![Inicio del escritorio en el banco](../../Reports/desktop-0.png)

[Cabina](../../Reports/desktop-1.png) y [Sistema](../../Reports/desktop-2.png)
son superficies de prueba. No muestran telemetria de la maquina.
El [paisaje](../../ring3/desktop/skyline.rs) se dibuja con aritmetica entera
y el [alfabeto](../../ring3/desktop/typeface.rs) usa una matriz propia.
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

## Coste y camino a Ring 3

El [informe](../../Reports/desktop-host.json) mide 1920000 B visibles.
El banco usa un paso de 807 y una reserva de 1936808 B incluidos testigos.
El objeto sin enlazar mide 7826 B de texto y 1128 B de datos segun
llvm-size. Esto no incluye el coste de enlazar ni las pilas finales.
Sin asignador en el compositor. El ejecutor de pruebas usa memoria y
E/S del anfitrion. Tiempo de cuadro, vatios y temperatura sin medir.

Verde en host para los cinco cuadros y las protecciones del banco.
Amarillo para rendimiento y uso interactivo. Rojo para entregar memoria
de dispositivo sin objeto acotado. Antes de ejecutar en la placa faltan
el resultado de la [05](../Metal/SONDA-05.md), el prestamo revocable
y el enlace del cliente con un presupuesto propio. Primero comprobar
en QEMU la retirada durante un dibujo y el rechazo de un handle viejo.
Para entrada fisica faltan ademas aislamiento PCI, DMA e IRQ de USB.

Reproducir con `python -B -m tools desktop_preview`. La opcion
`--record` actualiza las capturas y el informe tras revisar el cambio.
