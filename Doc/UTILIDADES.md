# Utilidades para BMO-X2_R

Inventario de la copia local en 3a5fcdf y seleccion de referencias, no
lista de paquetes instalados ni promesa de compatibilidad. "Anfitrion"
es Windows, donde se construye BMO; "invitado" es BMO en QEMU. Ser Rust
no convierte una aplicacion en binario nativo para el invitado.

## Lo que ya existe

- python -B -m tools lista 80 entradas: compilacion y grafo,
  arranque y cierre, USB, audio, Doom, escritorio, CABINA, Ryzen y
  bancos negativos. La mayoria se ejecuta desde Windows; no son 80
  programas dentro de BMO. Ver [catalogo](../tools/README.md).
- Windows tiene Git, NASM, rustup, rustc, Cargo y WinGet en PATH.
  rustc activo: 1.99.1. rustup registra x86_64-unknown-none en la
  cadena activa. No encontre rg ni fd en el PATH de esta sesion.
- Ring 3 ya tiene el campo de texto, entrada USB virtual, superficies,
  demostraciones de IPC, CABINA, audio y Doom. No hay un Explorador
  general ni un servicio de archivos integrado al escritorio verificado
  en esta copia. El acceso particular de Doom al WAD no sustituye eso.
- El BMO original ya tiene el diseno ESTRATOS: copiar al escribir, publicar
  nuevas raices y conservar historial. Es referencia para otro arbol,
  no una funcion que se deba contar como integrada aqui.

## Para desarrollar y ordenar repos

| Referencia | Utilidad para BMO | Decision |
| --- | --- | --- |
| [rustup](https://github.com/rust-lang/rustup) | Elegir version y destino de Rust sin mezclar compiladores con el entorno del invitado. | Anfitrion. Registrar versiones antes de actualizar. |
| [Cargo](https://github.com/rust-lang/cargo) | Espacio de trabajo, lockfile y pruebas de las bibliotecas Rust. | Ya se usa. Conservar Cargo como autoridad de dependencias Rust. |
| [mise](https://github.com/jdx/mise) | Versiones por proyecto y tareas cuando haya que coordinar varios lenguajes. | Referencia para HOST; no introducir otra capa mientras baste un inventario. |
| [just](https://github.com/casey/just) | Recetas cortas para probar o generar informes. | El catalogo de BMO ya resuelve parte de esto. Evitar dos entradas equivalentes. |
| [Git worktree](https://git-scm.com/docs/git-worktree) | Separar pruebas de la copia que el usuario tiene abierta. | Usar en el anfitrion; artefactos pesados separados de las fuentes. |
| [Lazygit](https://github.com/jesseduffield/lazygit) y [Delta](https://github.com/dandavison/delta) | Revisar exactamente que va al commit y leer diffs largos de ASM o JSON. | Opcionales en el anfitrion; no reemplazan Git. |
| [ripgrep](https://github.com/BurntSushi/ripgrep) y [fd](https://github.com/sharkdp/fd) | Buscar contenido y nombres respectivamente, sin indexar todo el build. | Para fuentes versionadas ya se puede usar git grep. Opcionales en Windows. |
| [WinGet manifests](https://github.com/microsoft/winget-pkgs) | Separar el catalogo de recetas de instalacion y los paquetes. | Inspiracion para un catalogo BMO, no ejecutar instaladores Windows. |

## Para construir en Ring 3

| Area | Proyectos de referencia | Que copiar como idea, no como dependencia |
| --- | --- | --- |
| Explorador grafico | [Files](https://github.com/files-community/Files), [panel doble](https://files.community/docs/features/dual-pane) | Dos paneles, pestanas y operaciones que muestran el destino. Empezar por lectura y navegacion; nada destructivo. |
| Explorador de terminal | [Yazi](https://github.com/sxyazi/yazi), [OrbUtils](https://github.com/redox-os/orbutils) | Yazi: listar sin bloquear y cancelar vistas previas al moverse. OrbUtils: utilidades pequenas sobre un escritorio propio. No asumir sus APIs ni copiar el backend. |
| Archivos y busqueda | [uutils](https://github.com/uutils/coreutils), [ripgrep](https://github.com/BurntSushi/ripgrep), [fd](https://github.com/sharkdp/fd) | Crear contratos de listar, info y leer. Despues cmd list/stat/cat/find; copiar y borrar requieren otros permisos. |
| Terminal | [Nushell](https://github.com/nushell/nushell), [Ratatui](https://github.com/ratatui/ratatui) | Resultados tipados para conectar CABINA y archivos; separar la vista del ejecutor. Primero editor de linea y comandos internos, no un shell completo. |
| Editor | [Helix](https://github.com/helix-editor/helix) | Separar estado del documento, seleccion y dibujo. Posponer Tree-sitter, LSP y plugins. |
| Texto y emoji | [unicode-segmentation](https://github.com/unicode-rs/unicode-segmentation), [HarfBuzz](https://github.com/harfbuzz/harfbuzz), [Noto Emoji](https://github.com/googlefonts/noto-emoji) | Separacion de grafemas, composicion de glifos y fuente son tres piezas. Medir costo y revisar licencias por separado. |
| Uso de recursos | [Mission Center](https://missioncenter.io/), [btop](https://github.com/aristocratos/btop) | CABINA mantiene su propia evidencia; tomar diseno, series historicas y filtros, no lecturas de Linux. |
| Recuperacion | [Restic, diseno](https://github.com/restic/restic/blob/master/doc/design.rst) | Separar politica de snapshots, comprobacion y restauracion. Mantener ESTRATOS como diseno nativo; snapshot local no es una copia externa. |
| Paquetes | [WinGet manifests](https://github.com/microsoft/winget-pkgs), [rustup](https://github.com/rust-lang/rustup) | Manifiesto por destino y version; seleccionar versiones instaladas con cambio reversible. Primero listar y comprobar un paquete local; red e instalacion despues. |

## Prioridades propuestas

1. HOST: inventario breve de compiladores, destinos, versiones y rutas
   publicas, mas comandos de verificacion y limpieza en modo inventario.
   No instalar ni actualizar automaticamente al verificar.
2. Ring 3: Explorador solo lectura sobre un arbol de prueba. Listar,
   entrar, volver, ver metadatos y previsualizar un texto o WAD sin
   conceder acceso directo a disco. Probar una ruta fuera de permiso y
   una previsualizacion cancelada. El mismo contrato debe servir a
   terminal y escritorio sin cambios propios de apps en Ring 0.
3. Ring 3: editor por grafemas, busqueda y persistencia sobre ese
   contrato. Adaptar del BMO original los conceptos de ESTRATOS que se
   puedan comprobar sin mezclar los dos repos.
4. Paquetes nativos, red y descargas despues del almacenamiento y las
   pruebas de recuperacion. No agregar al kernel formato de paquetes,
   politica de instalacion, parser del shell ni estado de ventanas.
