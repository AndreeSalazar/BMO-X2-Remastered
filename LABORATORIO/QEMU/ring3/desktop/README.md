# Escritorio de Ring 3

Este árbol agrupa el código por responsabilidad. Los perfiles de prueba
conservan sus comandos y el kernel no cambia de sitio.

| Carpeta | Contenido |
|---|---|
| `apps/cabina/` | Panel, inventario, diario y temas. El [contrato v0.1](../../Doc/Ring3/CABINA-V01.md) no cambia. |
| `apps/terminal/` | Terminal y controles REDZ. |
| `render/` | Compositor, tipografía, paisaje, regiones y animación. |
| `workspace/` | Espacios y estado de las instancias de aplicaciones. |
| `surface/` | Búferes, regiones modificadas, comprobantes de presentación y transporte de superficies. |
| `qemu/` | Entradas y enlazado de los perfiles de escritorio Q35. |
| `doom/` | Pruebas del invitado para WAD, memoria, color y controles de Doom. |

`lib.rs` es la entrada de la biblioteca. `navigation.rs` conserva su ruta
porque la consume también el perfil unificado; la reordenación no modifica
ese perfil. El puente de audio y los bancos siguen en `tools/`; el módulo
de audio del invitado sigue en `ring3/audio/`. Las instantáneas históricas
pueden citar rutas del checkout con el que se obtuvieron.
