# GRAFITO-BMO / escritorio nativo Ring 3

Version: [VERSION](VERSION) y [CHANGELOG](CHANGELOG.md).

Estado QEMU, no metal. Perfil visual independiente del Grafito Linux.
Decision del propietario: traer la identidad visual sin DRM/KMS.
No utiliza Wayland, Vulkan, Linux, libdrm ni dependencias de drivers
externos. BMO conserva la salida de filas de 800x600 ya comprobada.

Referencia visual: Grafito de ULTRA-LinuX, checkout historico
731165f2c57c15db3c50de7c529ae3faa83fc003, estilo grafito/capsulas,
dock, rombo y navegacion por espacios. Implementacion nueva en Rust
propio de BMO; no se copio el compositor GPL ni se modifico ULTRA.
La tipografia es IBM Plex Sans 16 px, del catalogo OFL fijado por BMO,
rasterizada en el anfitrion, con atlas compacto de cobertura de 2 bits.

## Comportamiento

- Barra superior con nueve espacios y control, dock de cuatro paneles.
- Centro de control flotante, toggle superior, cierre real izquierdo y clic exterior sin perder espacio.
  Pantalla y red informan; Fondo y Dock son ajustes reales.
- Barra de titulo centrada y control coral funcional; version visible en inicio.
- Estado y geometria (state.rs), paleta (theme.rs) y dibujo (scene.rs) separados; aun un solo cliente CPL3.
- Respuesta al cursor en menu Grafito, controles y dock; clic en Grafito abre Sistema.
- Al entrar en barra/dock se repinta esa banda, sin animacion ni polling.
- Inicio, espacios, controles y sistema con datos reales del perfil.
- F1 vuelve a inicio, F2 espacios, F3 control, F4 sistema; 1..9 selecciona.
- Fondo Aurora/Grafito (F5) y dock visible/oculto (F6), tanto por tecla
  como por clic en Controles. Cuatro combinaciones, ajustes de sesion.
- F5/F6 actuan solo al pulsar, no al soltar. Se puede reabrir Controles
  con F3 o la barra superior aunque el dock este oculto. No persistencia aun.
- El atlas usa un diccionario de filas de 2 bits sin perder coberturas.
- Clic sobre los espacios del panel o la barra selecciona un espacio.
- El puntero usa eventos del driver existente. Reposo sin animacion.
- Movimiento: repinta una banda, no todos los 600 renglones; comprobado
  60 filas al mover 30x40 px. Cambios de panel o ajuste dibujan cuadro completo.
- El panel Sistema indica que el terminal BMO es un perfil separado.
  No simula ejecutar aplicaciones, ni presenta CPU/GPU/red falsos.

## Banco de ventanas independientes (0.1.6)

Perfil QEMU separado del shell de escritorio. Comparte tema y raster
de texto, no hereda una aplicacion ficticia. Dos clientes sinteticos
tienen handles y estado CPL3 propios; no son aplicaciones generales.
La composicion trabaja sobre copias privadas de dos superficies 8x4
XRGB, convertidas sin perdida a RGB24 (192 B total), prestadas por el protocolo apps existente. No se
mantiene una referencia a la pagina del trabajador al cruzar IPC.

- F1/F2 o Cliente A/B del dock: crear y enfocar. Clic sobre ventana: enfocar;
  en el contenido: actualizar solo su cliente. Arrastrar cabecera:
  mover sin enviar otra solicitud al cliente. Boton coral o F3: cerrar.
- Reabrir B crea otra generacion, los handles viejos devuelven -2.
- F7, exclusivamente en este banco: comando intencionalmente invalido
  para el cliente enfocado; se verifica -6, retirada y nuevo arranque
  de B sin reiniciar al gestor ni cambiar A.
- Un desplazamiento de 40x30 px repinto 288/600 filas, sin actualizar
  las superficies. En reposo se espera la entrada, no hay cuadros nuevos.
- Cache entre 0x402cc0 y 0x402d80, fin de scanline exactamente en 0x402cc0.
  El verificador mide la pila y exige al menos 32 B de distancia.
  Se corrigio una colision cache/pila antes de aprobar el banco.
- Lector 7104/7168 B, pila 600 B, margen cache/pila 32 B.
  No se amplio Ring 0, ni se activo DMA, ni se uso DRM/KMS/Vulkan.

    python -B -m tools.desktop.grafito_windows

Evidencia: Reports/grafito-windows.json y dieciseis capturas reales y detalle ampliado sin interpolacion.
El shell 0.1.12 conserva los ajustes de 0.1.5; integrar las ventanas
con su dock, espacios y configuraciones es el siguiente trabajo.

## Puntero y movimiento (0.1.8)

Silueta vectorial original, raster 16x20 px con muestreo 12x12,
interior oscuro, contorno claro/cian con cobertura parcial y
hotspot (0,0) estable. El puntero no interpola su posicion ni se retrasa.
El shell cambia el contorno en controles interactivos. El banco de
ventanas tiene un halo de clic: presionar, soltar, expandir y desaparecer.
Dos vencimientos WAIT ya existentes (~50 ms cada uno) finalizan el
efecto, con solo 33 filas por cuadro; no hay bucle activo ni animacion
permanente. Movimiento cancela el halo saliente; F8 desactiva el efecto.
Se comprobo la ausencia de nuevos cuadros durante 200 ms en reposo,
con y sin movimiento reducido. El perfil shell esta practicamente al
limite (32 B libres); la animacion temporizada se valida solo en el banco.

Referencias: [Apple Pointing devices](https://developer.apple.com/design/human-interface-guidelines/pointing-devices),
[Apple Motion](https://developer.apple.com/design/human-interface-guidelines/motion) y
[KDE Cursor themes](https://develop.kde.org/docs/features/cursor/).
No se reutilizan imagenes de Apple ni KDE: las filas del cursor son propias.
El generador tools.desktop.cursor_shape verifica el raster reproducible.
Se verifica un pixel de borde semitransparente sobre la superficie
real, y el halo con cobertura parcial. Durante arrastre el cursor cambia
a cuatro direcciones con el mismo punto de seleccion; al soltar vuelve
a la flecha.

## Transicion de ventanas (0.1.9)

- Amarillo minimiza; coral cierra. F5 minimiza el cliente enfocado.
- El dock Cliente A/B abre o recupera la ventana existente. Un punto
  amarillo indica cliente minimizado. No se destruye ni recrea el handle.
- Dos fases acotadas desplazan una miniatura escalada de la superficie
  RGB24 realmente recibida desde/hacia el dock; no un cuadro inventado.
  No es el efecto Genie de macOS ni una animacion a 60 Hz.
- La miniatura usa la misma rutina que el mosaico normal. Un clic no
  espera a la animacion: completa la transicion y se procesa el input.
  La superficie minimizada no recibe eventos. F8 elimina la transicion.
- Prueba: clic en amarillo de B, comprobar dos fases, contenido y
  generacion, clic en su antiguo espacio sin actualizar B, recuperacion
  por dock, mismo handle y secuencia, mismos pixeles. F8 prueba ademas
  minimizar y restaurar sin fases. Persisten los rechazos y recuperacion
  de fallos del banco anterior.

Movimiento sobre BMO sin animacion permanente; implementacion usando
los vencimientos de WAIT existentes. No se modifica Ring 0.

## Geometria maximizada (0.1.10)

- Verde o F6 intercambia coordenadas normales y maximizadas. Region
  maxima disponible: (16,60), 768x464 en el perfil 800x600; deja barra y
  dock accesibles. No es pantalla completa ni un nuevo modo del driver.
- Los tres botones son funcionales: coral cerrar, amarillo minimizar,
  verde maximizar/restaurar. La ventana maximizada usa hitbox real de
  su nuevo tamano, no cambia identidad ni secuencia por el zoom.
- Se comprobo un clic dentro del area ampliada que actualiza solo B,
  restauracion a su posicion previa, F6, y minimizar/recuperar B
  maximizado con movimiento activado y reducido. La geometria original
  queda en el intercambio; no se vuelve a crear el cliente.
- El zoom cambia directamente de geometria con feedback del cursor;
  la animacion en dos fases corresponde a minimizar/recuperar.
- Se consolida el lanzamiento de ventanas en el dock, sin controles
  duplicados en la barra; el encabezado queda minimalista. Se compactan
  handles de 32 bits, recorrido de botones y estado de arrastre.

Sin ampliar Ring 0. El shell y el banco mantienen perfiles separados.

## Sistema de iconos (0.1.11)

Cuatro simbolos originales con trazo de 1,4 px, esquinas suaves,
cobertura parcial y proporcion coherente: casa, cuadricula, deslizadores
y pantalla. Se generan desde geometria vectorial sobre raster 16x16
con sobremuestreo. En el dock del shell se amplian a 32 px por duplicacion
de los pares de cobertura, sin otra textura; el color cian identifica
el panel seleccionado. El banco usa el mismo icono de pantalla a 16 px
para los dos clientes sinteticos, sin sugerir aplicaciones ajenas.

- El icono de casa abre Inicio; cuadricula, Espacios; deslizadores,
  Controles; pantalla, Sistema. Sus hitboxes y funciones no cambian.
- Banco: el ajuste efecto del dock y F8 invocan la misma accion.
- tools.desktop.icon_shape verifica la regeneracion exacta.
  QEMU coteja pixeles de los cuatro iconos del shell y ambos del dock
  del banco, mas los controles y estados de efecto.
- Sin biblioteca grafica, dependencias nuevas en Ring 3 ni recursos
  de terceros. Referencia de convenciones: https://develop.kde.org/hig/style/icons/
  Los dos perfiles estan al limite: no agregar subsistemas residenciales.

## Frontera raster y control (0.1.12)

Tres responsabilidades en el banco de ventanas: surface_worker.rs produce
el mosaico de cada aplicacion; surface_cache.rs valida el recibo y copia
el prestamo; window_render.rs pinta filas Rust sin unsafe, handles ni
INVOKE. surface_protocol.rs centraliza los comandos y secuencias 1..255
con pruebas HOST exhaustivas (0..255 x 0..256, opcodes validos e invalidos,
255 valores XRGB de relleno mas cero). Se comprueba en QEMU la limpieza
de exactamente 96 bytes del cliente cerrado, sin tocar el vecino.

Perfil adicional, no reemplaza el shell refinado:

    python -B -m tools.desktop.grafito_render_service

El coordinador CPL3 atiende entrada, mantiene geometria y selecciona
filas sucias. Un segundo contexto CPL3 recibe una palabra de 38 bits
(fila, pagina, panel, estilo, x, y), sin punteros ni permisos de pantalla.
Valida los limites, dibuja una fila de 800 XRGB en su prestamo privado,
devuelve la palabra exacta y queda suspendido. El coordinador copia
3200 B antes de pedir otra fila y solo el coordinador puede presentar.
Las dos instancias comparten el RX de plantilla (no ejecutables
independientes aun); tienen datos privados y una concesion por turno.
No hay nuevo byte supervisor, DMA, DRM/KMS ni aceleracion grafica.

F7, solo en el perfil de diagnostico, solicita una fila imposible (1023).
El trabajador falla (-6), el token anterior se rechaza (-2), el
coordinador crea una generacion nueva y repinta conservando estado.
La prueba comprueba que el cuadro recuperado es identico byte por byte
en RGB, la copia de la fila coincide y el puntero repinta 60/600 filas.
Reposo sin cuadros durante 200 ms. El perfil no abre aplicaciones
generales; el banco original conserva su apariencia y las dos ventanas.

Medida: lector raster 7052/7168 B, pila 440 B; banco de ventanas
7104/7168 B (60 B recuperados) y shell 7136/7168 B.
Cada perfil se enlazo dos veces con resultado identico.

Coste: 600 INVOKE al raster por cuadro completo, 1920000 bytes copiados,
mas los 600 INVOKE de salida. Este es un banco de separacion, no una
optimizacion de FPS. QMP mide tiempo extremo a extremo en QEMU,
no input lag fisico ni cadencia de pantalla. No activarlo como shell
principal. Errores inesperados del renderizador aun detienen al lector;
recuperacion automatica acotada y publicacion atomica quedan pendientes.

Siguiente frontera: agrupar filas en franjas o tiles con recibos y cuota,
comparar el coste con el camino directo, y exigir capacidad documentada
para un mapa distinto antes de cargar servicios con RX independientes.
No ampliar el CORE para maquillar el limite de 7168 B.

## Evidencia del shell

```powershell
python -B -m tools.desktop.grafito_shell
```

Dos enlaces identicos, verificador de binario y cotejo de supervisor RX
contra apps-baseline (solo inmediato del limite de cliente puede variar).
CPL3 en banco Q35 aislado, sin NIC; RAM/pilas de perfil existentes.
Lector 7136 de 7168 bytes, pila 360 bytes. No instalacion ni cambio de CORE.
Capturas reales en Reports/grafito-bmo-*.png y recibos/hashes en
Reports/grafito-bmo-shell.json. Resolucion 800x600; no fingir 1080p.

## Evolucion

0.1.5: configuracion de sesion, compresion de filas del atlas, sin crecer el lector.
Siguiente: integrar el banco de clientes independientes con el shell,
  ampliar la presentacion propia y probar ventanas de aplicaciones reales.
0.2: backend de presentacion nativo de BMO con mayor resolucion,
  mediciones de limites y pruebas separadas (no DRM/KMS).
0.3: integrar superficies/apps reales y ciclo de vida de ventanas;
  el editor y terminal ya existen como perfiles independientes.
0.4: entradas/atajos, notificaciones, configuracion persistente y audio.
0.5: ruta GPU propia solo tras drivers nativos y pruebas reales.
Cortes son objetivos, no promesa de fecha o madurez.

REDZ 0.5.1 (95dd0a7) se pausa por decision del propietario, no
certificacion global ni metal. No se cambian sus crates en este corte.
