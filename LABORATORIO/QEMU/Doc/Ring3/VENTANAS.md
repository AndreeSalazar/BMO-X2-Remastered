# Ventanas de BMO en Ring 3

## Texto: primer marco nativo

`python -B -m tools text_live --show` abre el banco Q35. F4 entrega el
teclado a Texto y Esc lo retira sin cerrar ni borrar la edicion.
El marco cian indica foco real; sin foco baja a morado. Barra y contenido
se pintan aparte. Una edicion actualiza 32 filas; cambiar el foco
actualiza el marco entero (94 filas). No hay codigo ni arte de COSMIC.

`python -B -m tools text_live` verifica los colores del marco, el titulo,
la seleccion, el rechazo de escritura sin foco y los flancos USB.
Se verifica que el supervisor solo cambia el inmediato del limite RX
existente, sin modificar el controlador, las paginas ni las llamadas.

## Integracion con Escritorio

1. Reutilizar el compositor y la ruta de superficies de aplicaciones.
   El compositor decide marco, orden y foco; Texto conserva su contenido.
   No agrandar el lector directo para meter el escritorio y las apps.
2. Validar dos apps en el mismo arranque: cambiar con Super + teclado
   numerico, escribir en la otra y volver a Texto con su seleccion intacta.
   Arrastrar el marco o perder foco no debe producir escritura.
3. Con ese contrato, integrar CABINA y el espacio de juego; despues
   añadir ajuste a bordes y atajos. Mantener el cursor Menta como base;
   BreezeX debe seguir siendo una opcion externa, sin incrustar sus
   recursos en la imagen oficial.

Referencias de diseno: [COSMIC](https://system76.com/cosmic) para marco
y acentos; [Orbital](https://github.com/redox-os/orbital) para separar
cliente y compositor; [i3](https://i3wm.org/screenshots/) para espacios.


## Fuentes locales del banco Q35

- Editor: JetBrains Mono NL Regular 15 px, sin ligaduras. Render a escala
  nativa y una celda por caracter. Latin basico y los mismos 28 caracteres
  extra de Texto; no hay soporte general de Unicode ni de emojis.
- Interfaz: IBM Plex Sans Regular 18 px, con cuatro niveles de cobertura
  en el titulo. Este banco no modifica CABINA ni la fuente del escritorio.
- Primera vez: `python -B -m tools text_live --fonts --fetch-fonts --show`.
  Luego: `python -B -m tools text_live --fonts --show`. Se necesita Pillow
  en el anfitrion. Sin `--fonts` se conserva el banco original.
- El atlas se prepara antes de arrancar y usa las dos paginas de solo
  lectura/ejecucion del perfil Q35 de aplicaciones, sin nueva llamada
  ni ampliacion de los mapas del perfil. No se usa el lector de 4 KiB.
- Los TTF y derivados locales no entran en Git. El generador verifica
  las sumas de ambos TTF y conserva sus avisos OFL independientes, tanto
  en la cache como junto al atlas. Apache 2.0 permanece en el codigo BMO.
  No redistribuir la imagen de prueba sin los avisos/licencias aplicables.


## Estandar visual: Noche (opcional)

- Lanzar: `python -B -m tools apps_bench --night --show`.
  Verificar: `python -B -m tools apps_bench --night`.
  El comando sin `--night` mantiene el escritorio anterior.
- Paleta comun en `ring3/desktop/style/palette.rs`. Carbon de fondo,
  morado para superficies y blanco suave para leer; el cian marca el
  foco. Un punto violeta significa instancia abierta; no basta el color:
  el espacio activo tiene contorno y numero destacado.
- La barra usa margenes de 8 px. Se puede usar el raton o F4 (Pixel),
  F5 (Barras), F2 (vista rapida de Cabina) y F3 (Sistema). La X y F6
  cierran la instancia actual. Esc sale de los paneles; Super con
  teclado numerico cambia de espacio. No hay botones de adorno.
- Se comparte geometria entre raton y dibujo. El paso del puntero por un
  control repinta su zona; cuando no cambia de control se conservan las
  bandas de dano del puntero. No hay sombras animadas ni sondeo visual.
- Se comprueba la seleccion de espacios, apertura/cierre con raton,
  uso por teclado, borrado de los recursos cerrados, persistencia de
  la otra instancia y restauracion de pixeles. Los dos enlaces son
  iguales; se coteja el supervisor contra el perfil previo de apps.
- Limites de esta entrega: la vista rapida no es la Cabina completa.
  Texto conserva su banco; Noche comparte sus colores, pero el
  escritorio sigue usando la fuente compacta. IBM Plex general,
  ventanas arrastrables y el resto de estados del puntero quedan
  para el compositor con apps reales.


## Grafito (alternativa a Noche)

- `python -B -m tools apps_bench --graphite --show`.
  La primera vez, agrega `--fetch-fonts` si IBM Plex aun no esta
  en la cache. El anfitrion necesita Pillow. Sin `--show` se
  ejecuta la prueba de QEMU. Noche se conserva con `--night`.
- Rust dibuja paneles lisos, esquinas recortadas y una barra flotante.
  Los acentos indican el foco o una instancia ocupada, no enmarcan
  todos los botones. Conserva teclado, raton y los nueve espacios.
- IBM Plex Sans de 14 px en etiquetas. Se genera localmente un atlas
  compacto con cuatro niveles de cobertura y se cotejan sus pixeles
  en QEMU. La fuente y derivados no se suben a Git; el banco conserva
  el aviso OFL junto al atlas. El codigo de Ring 0 no cambia.
- Cabina sigue siendo la vista rapida; Texto y sus fuentes no cambian.


## Sesion integrada: Guion y Barras

- `python -B -m tools apps_bench --primary --show`. Abrir Texto
  (ahora [Guion](GUION.md)) con F4, cambiar al espacio 2 con Super + Num 2 (o el selector de la
  barra), abrir Barras con F5 y regresar con Super + Num 1. F6 o
  Cerrar retira la app activa. Los botones superiores hacen lo mismo.
- Tambien se puede probar sin `--show`. Si no hay IBM Plex local,
  agrega `--fetch-fonts`. La licencia OFL permanece junto al atlas.
- El compositor pinta el marco y entrega el teclado solo al slot
  activo. Texto guarda las celdas y la seleccion en el estado privado
  de su instancia; publica celdas y posicion en una hoja que el
  compositor lee. Al salir se limpian los modificadores pendientes
  sin borrar texto, cursor ni seleccion. Barras mantiene su propia
  superficie y no recibe caracteres.
- Se usa el mismo perfil de aplicaciones: dos paginas de codigo
  compartido y estado y superficie privados por instancia. No se
  agregan llamadas ni se cambia el codigo del supervisor. Los ELF
  de dos enlaces se cotejan entre si y el supervisor con su referencia.
- El ensayo escribe castellano con tildes, deja una seleccion,
  edita las barras del otro espacio, vuelve y verifica la seleccion
  tanto en memoria como en pantalla. Cerrar y reabrir Texto cambia
  su generacion sin tocar Barras.
- Esta es la primera sesion integrada, no un cambio de escritorio
  por defecto. Usa la paleta de Grafito e IBM Plex en los titulos.
  El contenido escrito usa el atlas compacto; el modo separado
  de Texto conserva JetBrains Mono y la repeticion sostenida.
  CABINA completa y Doom aun no arrancan desde esta sesion.


## Arranque_Principal (candidato Q35)

- `python -B -m tools apps_bench --primary --show`: entra en la
  sesion de Texto y Barras con el puntero Menta de dos tonos.
  Agrega `--breeze` para probar la flecha BreezeX Dark local.
  Sin `--show` se verifican arranque, entrada, estado de ambas apps
  y, con BreezeX, punto de clic, recorte y restauracion pixel a pixel.
- El editor de la sesion principal ahora se llama [Guion](GUION.md).
- La ESP virtual generada para ese comando tiene una unica entrada,
  `Arranque_Principal`. No carga PAUSE, REPOSO ni ninguna imagen anterior.
  Los perfiles de diagnostico que se usan en los contratos no son
  opciones de este menu y conservan sus comandos de prueba.
- La variante BreezeX convierte unicamente la flecha regular, conserva
  el hotspot y deja su GPL y el origen fuera del codigo Apache.
  Es una compilacion local de prueba, no un cargador de temas en
  caliente, ni una imagen lista para publicar o instalar.
- Se verifica en QEMU; no es reemplazo de la entrada Ryzen fisica.
  No se cambia A:, su menu de pruebas, la NVRAM, Windows ni ULTRA.
  No retirar los archivos de recuperacion antes de validar en metal
  el mismo arranque integrado con USB, video y limites del supervisor.
