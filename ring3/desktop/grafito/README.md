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
- Barra de titulo centrada y control coral funcional; version visible en inicio y Sistema.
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
  53 filas al mover 30x40 px. Cambios de panel o ajuste dibujan cuadro completo.
- El panel Sistema indica que el terminal BMO es un perfil separado.
  No simula ejecutar aplicaciones, ni presenta CPU/GPU/red falsos.

## Evidencia

```powershell
python -B -m tools.desktop.grafito_shell
```

Dos enlaces identicos, verificador de binario y cotejo de supervisor RX
contra apps-baseline (solo inmediato del limite de cliente puede variar).
CPL3 en banco Q35 aislado, sin NIC; RAM/pilas de perfil existentes.
Lector 7102 de 7168 bytes, pila 352 bytes. No instalacion ni cambio de CORE.
Capturas reales en Reports/grafito-bmo-*.png y recibos/hashes en
Reports/grafito-bmo-shell.json. Resolucion 800x600; no fingir 1080p.

## Evolucion

0.1.5: configuracion de sesion, compresion de filas del atlas, sin crecer el lector.
Siguiente: particionar los servicios de UI en clientes independientes; limite RX casi lleno.
0.2: backend de presentacion nativo de BMO con mayor resolucion,
  mediciones de limites y pruebas separadas (no DRM/KMS).
0.3: integrar superficies/apps reales y ciclo de vida de ventanas;
  el editor y terminal ya existen como perfiles independientes.
0.4: entradas/atajos, notificaciones, configuracion persistente y audio.
0.5: ruta GPU propia solo tras drivers nativos y pruebas reales.
Cortes son objetivos, no promesa de fecha o madurez.

REDZ 0.5.1 (95dd0a7) se pausa por decision del propietario, no
certificacion global ni metal. No se cambian sus crates en este corte.
