# Puntero del escritorio Ring 3

El raton entrega movimiento y botones. El escritorio decide foco, zona
y forma; el compositor pinta el puntero encima de la ultima superficie.
No se necesita cambiar Ring 0 ni el contrato xHCI.

## Lo que ya funciona

- [horizon.rs](../ring3/desktop/render/horizon.rs) pinta la flecha actual:
  16 filas, acento menta y centro oscuro, punta en la coordenada exacta
  de clic. [spaces.rs](../ring3/desktop/workspace/spaces.rs) conserva la
  posicion y el panel por espacio, y acota al rectangulo de pantalla.
- [damage.rs](../ring3/desktop/surface/damage.rs) une las filas del dibujo
  viejo y nuevo al moverlo. Con altura 16 las dos bandas suman como
  maximo 32 filas, no un cuadro completo. Es recuento de filas, no
  medicion de latencia ni de consumo.
- [pointer_qemu.py](../tools/desktop/pointer_qemu.py) ya coteja bordes,
  clics sobre paneles, huecos que no responden, posiciones por espacio,
  y retirada y reconexion del raton.

## Referencias elegidas

| Proyecto | Idea que vale la pena tomar |
| --- | --- |
| [Bibata Modern Ice y Original Ice](https://github.com/ful1e5/Bibata_Cursor/blob/main/README.md#variants) | Comparar borde redondo con punta aguda. Mucho mejor referencia de contraste que hacer el cursor completamente neon. |
| [BreezeX](https://github.com/ful1e5/BreezeX_Cursor) | Familia oscura/clara y escalas para distintas resoluciones. Conservar la misma identidad cuando cambie el tamano. |
| [Capitaine](https://github.com/keeferrourke/capitaine-cursors) | Alternativa sobria inspirada en macOS y Breeze, opcional frente a Neon. |
| [W3C: cursor y punto activo](https://www.w3.org/TR/css-ui-4/#cursor) | Separar la forma que se pinta del pixel que decide clic o seleccion. El destino visible superior gana. |

Tomar estas referencias como diseno, no importar sus PNG, SVG ni
paquetes. Crear formas propias BMO. No hace falta un cargador de temas
XCursor ni cursores .cur/.ani para el primer paso.

## Primera entrega sugerida

- Neon: flecha clara, borde exterior oscuro y acento cyan discreto.
  Conservar como opcion el puntero menta actual. Probar primero en la
  caja de 16 filas a 800x600 para conservar el costo de repintado.
- Tres formas: flecha en fondo, mano sobre controles y barra I al
  entrar a un campo de Texto editable. La barra alinea su centro con
  el punto activo sin desplazar las coordenadas del raton; la forma
  cambia solo si la zona efectiva cambia.
- En arrastre o seleccion, capturar el boton hasta su liberacion; al
  retirar el raton o cambiar de espacio, cancelar la captura. En Doom
  capturado, ocultar el puntero del escritorio y restaurarlo al salir.
- Despues, variantes 20/24, solo si mejoran legibilidad. Volver a calcular
  las filas del puntero anterior y nuevo usando el punto activo y
  el tamano reales, incluido un cambio de forma sin movimiento.
- Aceptacion: probar sobre sol, pinos y panel morado; incluidas las
  cuatro esquinas, cambio de forma sin mover, clic en el borde exacto,
  restauracion del fondo y el mismo costo en filas para el tema normal.
