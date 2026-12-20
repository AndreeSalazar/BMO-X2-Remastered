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
  temporizada ni una caja de escritura visible en el escritorio.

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
