# Contrato de escritura Ring 3

Tecla fisica no es texto. El transportador USB publica una palabra BMO
por flanco; el servicio de texto decide el caracter solo cuando la vista
tiene foco. Doom y otros juegos siguen recibiendo posiciones fisicas.
El raton no alimenta el compositor de texto.

- `bmo-ring3-text` es Rust `no_std`, sin dependencias de produccion.
- `TextInput::word` lee el evento binario actual; `TextInput::key`
  permite entregar el flanco desde otro lector HID.
- US y un mapa latinoamericano inicial: letras, signos habituales,
  enye, acento agudo, dieresis, AltGr+Q para arroba y AltGr+E para euro.
- Mayusculas, Bloq Mayus, bloque numerico, Enter, Tab, borrado, flechas
  e Inicio/Fin. Navegacion y edicion se emiten separadas de Unicode.
- El consumidor mantiene una instancia por asiento/sesion y controla
  el foco. En baja, sesion nueva o perdida de foco, debe llamar a
  `reset_session` o `focus(false)`. No se heredan teclas ni acentos.
  Los atajos Ctrl/Alt/Super no producen texto.
- No promete el mapa completo de Windows, teclados NKRO, IME, repeticion
  temporizada ni un editor general del escritorio.

Redox separa xHCI, USB HID y el servidor de entrada, y Orbital distingue
KeyEvent de TextInputEvent. Referencias, no se copio su implementacion:
[drivers](https://github.com/redox-os/drivers) y
[orbclient](https://github.com/redox-os/orbclient/blob/master/src/event.rs).

```powershell
cargo test --offline --locked --manifest-path ring3/Cargo.toml -p bmo-ring3-text
python -B -m tools typing_bench
```

El banco envia teclas sinteticas al USB virtual de Q35. Captura las
palabras que recibe el lector CPL3 de la imagen existente y las reproduce
en el componente Rust en el anfitrion. Verifica UTF-8, no renderizado ni
ejecucion del servicio de escritura dentro del invitado ni USB en metal.

[Informe QEMU + reproduccion host](../../Reports/ring3-text.json).

## Campo visible Q35

`python -B -m tools text_live --show` abre un perfil de prueba separado.
F4 enfoca; Esc o Super quitan el foco. El campo admite 36 caracteres,
insercion, Supr, Retroceso, flechas izquierda/derecha e Inicio/Fin.
Shift con flechas o Inicio/Fin extiende la seleccion; Ctrl+A selecciona
todo. Una tecla de borrado quita la seleccion de una vez, y escribir la
reemplaza. Mantener Retroceso borra primero un caracter, comienza a
repetir despues de siete vencimientos del WAIT de 50 ms y repite por
cada vencimiento posterior sin sondeo activo. Se cancela al llegar al
inicio, soltar Retroceso, perder el foco o retirar el teclado. Los
tiempos son nominales para periodos sin otra entrada. No agrega
un editor a Doom ni al escritorio principal. Usa el contrato de filas
existente, con una pagina RX para el lector y el limite del lector
generado al enlazar. El controlador USB y el resto del codigo supervisor
se comprueban contra el perfil de escritorio previo.

`python -B -m tools text_live` escribe y edita por USB sintetico en un
solo invitado; compara los pixeles del campo, prueba que no escribe sin
foco y guarda la [captura](../../Reports/ring3-text-live.png) y el
[recibo](../../Reports/ring3-text-live.json). Sigue sin ser prueba en metal.

## Estudio de edicion: Windows, Wine y Unicode

La prueba de texto actual borra una celda a la izquierda por flanco.
El decodificador HID entrega flancos, no repeticion al mantener la tecla.
El campo no guarda un ancla de seleccion y solo acepta valores BMP.
Esto deja separados tres trabajos: repeticion, seleccion y Unicode.

### Referencias y observaciones

- [Win32 WM_KEYDOWN](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-keydown):
  las pulsaciones mantenidas se convierten en mensajes repetidos del
  destino enfocado. [Win32 Edit](https://learn.microsoft.com/en-us/windows/win32/controls/about-edit-controls)
  separa reemplazo de seleccion, movimientos y deshacer.
- [Wine EDIT](https://github.com/wine-mirror/wine/blob/master/dlls/user32/edit.c):
  Retroceso borra primero la seleccion; en otro caso extiende hacia atras
  y borra el tramo. Es referencia de comportamiento, no codigo portado.
- [Unicode UAX #29](https://www.unicode.org/reports/tr29/) define limites
  de grafemas y palabras. [UTS #51](https://www.unicode.org/reports/tr51/)
  define datos emoji, secuencias ZWJ, tonos, banderas y presentacion.
- [Chromium Blink](https://chromium.googlesource.com/chromium/src/+/0aee4434a4db/third_party/blink/renderer/core/editing/state_machines/backspace_state_machine.cc)
  tiene tratamiento explicito de ZWJ, modificadores, selectores y pares
  regionales. [unicode-segmentation](https://github.com/unicode-rs/unicode-segmentation)
  es candidato Rust no_std como referencia de segmentacion; medir su
  coste antes de elegir una ruta de integracion.
- [Panel de emoji de Windows](https://learn.microsoft.com/en-us/globalization/fonts-layout/emoji):
  Win+punto es una accion del escritorio que inserta texto. No es un
  codigo HID distinto por emoji.

Sondeo local en controles nuevos y ocultos, con texto sintetico: se
posiciono el cursor en UTF-16 y se envio un Retroceso al control (WM_CHAR
en EDIT y WM_KEYDOWN en RICHEDIT50W). No se pulso una tecla fisica.

| Entrada | EDIT | RICHEDIT50W |
| --- | --- | --- |
| Seleccion de DEF en abc DEF ghi | Borra DEF | Borra DEF |
| e + U+0301 | Queda e | Queda e |
| Pulgar + tono | Queda el pulgar | Borra la secuencia |
| Bandera peruana | Queda el primer indicador | Queda el primer indicador |
| Mujer + ZWJ + portatil | Quedan mujer y ZWJ | Borra la secuencia |

No hay un solo comportamiento de borrado Unicode que copiar de Windows.
Para BMO se propone preservar grafemas completos por defecto. Una futura
fachada Win32 puede reproducir el comportamiento del control que emule.

### Orden propuesto para BMO

1. Repeticion de Retroceso en Ring 3 con reloj monotono, retardo y ritmo
   configurables. Cancelar al soltar, cambiar foco o retirar dispositivo;
   nunca reinyectar informes HID. No repetir Bloq Mayus ni atajos globales.
2. Seleccion con Shift+flechas y Ctrl+A; Backspace/Delete reemplazan la
   seleccion antes de borrar adyacente. Ctrl+Backspace borra palabra.
   Probar Home/End, pegar sobre una seleccion y deshacer una edicion.
3. Almacenar UTF-8 acotado y usar limites UAX #29. Validar los datos
   oficiales GraphemeBreakTest y casos de tono, bandera, ZWJ y acentos
   combinados. No recortar a mitad de secuencia ni exponer indices
   internos a Ring 0.
4. Insertar secuencias desde un selector Super+punto y un portapapeles
   limitado al campo enfocado. Probar primero el modelo; despues
   fuente de respaldo, composicion de glifos y renderizado de color.
   El cuadro de prueba ocupa casi su pagina RX: no meter tablas Unicode
   ni fuentes completas ahi. Medir un servicio editable de Ring 3.

## Integracion del editor al escritorio: lista de trabajo

Principio: combinar en el mismo escritorio, no en el mismo componente.
El escritorio es responsable del foco y del orden de los paneles; el
editor es responsable de texto, cursor, seleccion, repeticion y deshacer.
El compositor presenta la superficie concedida, no interpreta texto.
Ring 0 conserva los contratos generales, sin reglas de idioma ni widgets.

- [x] Campo de prueba en Ring 3: USB, escritura latina, seleccion por
  Shift+flecha, Ctrl+A, reemplazo y borrado.
- [x] Mantener Shift+izquierda/derecha extiende la seleccion en ambos
  sentidos sin mover el ancla. Usa vencimientos del mismo WAIT que
  Retroceso; no reinyecta informes HID. Soltar la flecha o Shift cancela.
- [x] Extraer el estado del campo a field.rs sin lecturas USB ni dibujos.
  Aun es una prueba acotada a celdas BMP; no es el editor final.
- [ ] Definir la entrega a una app enfocada: id de superficie, generacion
  de sesion, flanco de tecla y cambio de foco. Rechazar mensajes viejos.
- [ ] Crear panel "Texto" en el perfil de apps, usando sus superficies
  revocables. Prueba: escribir en Texto, cambiar a otro panel, comprobar
  que no recibe teclas, volver y recuperar el texto sin teclas pegadas.
- [ ] Repetir la prueba al cerrar y reabrir el editor; recuperar el foco
  sin reiniciar el escritorio. CABINA puede registrar motivo y sesion,
  pero no el contenido tecleado.
- [ ] Ctrl+Retroceso y Ctrl+flecha por palabra; Shift+clic y arrastre;
  inicio/fin por linea, desplazamiento y multilinea.
- [ ] Copiar, cortar y pegar con consentimiento del campo y separacion
  por sesion; deshacer/rehacer por operacion, no por repintado.
- [ ] UTF-8 y limites UAX #29 en una app Ring 3 con espacio propio;
  pruebas de emoji completo, marcas combinadas, ZWJ y banderas.
- [ ] Selector de emoji, fuente de respaldo, entrada con IME y pruebas
  de etiquetas, texto bidireccional y teclado fisico en metal.

No se integra copiando el banco completo al compositor: este perfil
mantiene el lector dentro de una pagina y no aporta un editor de
documentos ni implementa todavia el panel en el escritorio principal.
