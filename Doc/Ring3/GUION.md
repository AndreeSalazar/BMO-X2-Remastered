# Guion de BMO

Guion reemplaza la ventana de Texto de `Arranque_Principal`, no el
motor de escritura. Es una instancia Ring 3 con datos privados; el
compositor lee una superficie descriptiva con filas y tipos de bloque.
Barras usa otra instancia. No se cambian las llamadas del supervisor.

```powershell
python -B -m tools apps_bench --primary --show
```

- F4 abre **Guion**. F5 abre Barras en otro espacio. Super + Num o los
  botones de la barra cambian de espacio sin perder el texto.
- Tab cambia el bloque actual: accion, escena, personaje, dialogo.
  Escena tiene acento cian. Personaje y dialogo usan sangrias distintas.
- Enter avanza a la siguiente linea o agrega una al final. De personaje
  a una linea nueva pasa a dialogo; los otros bloques vuelven a accion.
  Arriba y Abajo mantienen un cursor por linea. Enter no divide una linea existente.
- Conserva teclado latino, tildes, seleccion de una linea, reemplazo,
  retroceso y Ctrl+A para la linea activa.
- Borrador en RAM: hasta seis lineas de 36 caracteres BMP. Cerrar
  descarta el borrador. Sin archivos, confirmacion de cierre,
  paginacion, exportacion o compatibilidad FDX por ahora. El modo
  `text_live` conserva las pruebas de escritura y las fuentes.

Sin `--show`, QEMU escribe cuatro bloques, cambia de espacio, vuelve,
prueba navegacion vertical y valida texto, formato y pixeles. Con
`--breeze` tambien comprueba el puntero local.

Referencia de diseno: [elementos de guion de Final Draft](https://kb.finaldraft.com/hc/en-us/articles/27646947570196-What-are-script-elements).
La implementacion y el formato de memoria son propios de BMO.
