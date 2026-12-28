# Herramientas del anfitrion

Ejecutar desde la raiz del repositorio con el Python que tiene Capstone.
El catalogo mantiene nombres cortos aunque los archivos cambien de carpeta.
Por ejemplo, el antiguo comando de amd_bench.py pasa a ser
`python -B -m tools amd_bench --review`. Los modulos internos se importan
por su ruta completa. El directorio del script no decide que modulo cargar.

| Area | Responsabilidad | Comando de referencia tras python -B -m tools |
|---|---|---|
| [host](host) | Compilacion Rust del anfitrion | Desde PowerShell usar `tools/build.ps1` |
| [core](core) | Autoridad, DMA, fallos, QMP y contabilidad | `test_fault_contract` |
| [boot](boot) | Entrega UEFI, marcadores e imagen de diagnostico | `wake --help` |
| [platform](platform) | ACPI, PCI, reloj y dimensionamiento DTE | `platform_bench --help` |
| [input](input) | USB, IPC, IRQ, inventario y recibos DMA | `input_review --bridge`, `typing_bench` |
| [services](services) | Procesos y servicios integrados | `unified_bench --review` |
| [amd](amd) | Inventario Ryzen, MP, MASTER, relojes SMP, FX, NMI y sondas BSP, AP, IPI y Rust | `survey_bench --ipi --review`, `master_bench --review --show`, `local_bench --review`, `pair_bench --review`, `rust_probe --review` |
| [desktop](desktop) | Cuadros locales, transporte y pantalla en Q35 | `desktop_preview`, `tile_bench --review`, `surface_bench --review`, `display_bench --review`, `display_bench --show` |
| [maintenance](maintenance) | Inventario de salidas temporales | PowerShell, ver limpieza |
| [metal](metal) | Evidencia fisica y simulaciones de cuarentena | `usb_b_bench --review` |

## Contrato v0.1

El HOST necesita las dependencias de Cargo.lock en la cache local.
Desde la raiz, usar el primer comando para revisar solo la declaracion.
El segundo vuelve a enlazar y verifica el contrato, los casos registrados
y los controles negativos. El tercero exige metal y devuelve 2 mientras
queden bloqueos.

```powershell
cargo run --offline --locked --manifest-path tools/host/Cargo.toml --target-dir build/host/cargo-v01 -- check-driver ring3/drivers/xhci/contract.json
python -B -m tools closure
python -B -m tools closure --require-frozen
```

## Desde las fuentes hasta la decision

1. `python -B -m tools` descubre las entradas. `python -B -m tools dependencies`
   importa los modulos en orden topologico. Detecta referencias locales
   ausentes, nombres ambiguos, ciclos y cambios respecto al
   [mapa registrado](../Reports/toolchain.json). El mapa muestra los imports
   Python, auxiliares declarados, entradas de los perfiles y comandos
   delegados por review_ring0. No instala herramientas ni deduce las
   dependencias internas de programas externos.
2. [build.ps1](build.ps1) y [verify.py](verify.py) conservan sus rutas.
   [verify_elf.py](core/verify_elf.py) valida los segmentos ELF y las tablas
   tempranas. En Doom USB, [doom_usb_live.py](doom/doom_usb_live.py) prepara
   el banco y [doom_usb_observe.py](doom/doom_usb_observe.py) verifica lo
   que ocurre dentro de Q35.
   HOST usa NASM para Ring 0. Cada banco ensambla su propio perfil.
   Para [parked](amd/parked_bench.py) el [constructor](services/unified_bench.py)
   reutiliza el [contrato de entrada](input/input_contract.py). Rust
   genera los clientes de Ring 3. NASM registra sus includes y los binarios
   incorporados. El enlazador produce un ELF con simbolos y otro de arranque.
3. Capstone verifica las instrucciones, escrituras, operaciones especiales
   y destinos de la imagen. El [manifiesto](../kernel/manifest.json)
   vincula modulos y huellas con los registros de sitios. El control de
   dependencias coteja esas fuentes, incluidos los datos generados del Ryzen.
   El perfil base sigue su propio control en verify y review_ring0.
4. `python -B -m tools checkpoint` ejecuta el banco general.
   `python -B -m tools parked_bench` ejecuta QEMU con servicios y doce
   procesadores virtuales. Las salidas nuevas quedan en build/host.
   Revisar los cambios antes de repetir el banco con `--record`.
5. `python -B -m tools review_ring0` reconstruye y coteja las pruebas
   registradas sin arrancar el emulador. `python -B -m tools closure --require-frozen`
   termina con codigo 2 mientras el cierre fisico continue pendiente.

## Al agregar un modulo

Elegir un area y un nombre de comando unico. Mover el codigo compartido
a una dependencia comun si hay un ciclo. Declarar los auxiliares de otros
lenguajes en [dependencies.py](dependencies.py). Al cambiar contratos
repetir los bancos afectados. Contrastar el nuevo mapa con
`python -B -m tools dependencies --record` y revisar el diff antes del commit.
El registro del mapa no modifica el manifiesto ni promueve evidencia a metal.

## Limpieza de ejecuciones

Con los bancos detenidos, ejecutar `./tools/maintenance/clean-runs.ps1`
en PowerShell desde la raiz. Sin argumentos solo lista candidatos y bytes
logicos. Revisar esa lista antes de usar `-Apply`, que vuelve a calcularla
y elimina los candidatos. No ejecutar durante compilaciones o revisiones.

- [El selector](maintenance/clean-runs.ps1) recorre solo hijos directos
  de `build/host` de familias y sufijos conocidos. Reserva el mas reciente
  por familia, incluidos los temporales tmp como un solo grupo.
- Exige marcas de compilacion, QEMU o preview y rechaza enlaces, nombres
  de respaldo y archivos ajenos al filtro. Solo admite BMO-X2 anidado
  en una ESP de ensayo identificada por el firmware de la maquina virtual.
- Conservar fuentes, manifiestos, `Reports`, herramientas, paquetes de
  instalacion y copias de retorno. Nunca usar esta tarea en el volumen EFI.
  Las ejecuciones filtradas se reconstruyen con el comando del area.
  La cifra de bytes no mide espacio fisico libre ni RAM del invitado.

Para los bancos nuevos, `./tools/maintenance/clean-runs.ps1 -Intermediates`
solo lista objetos de enlace y ELF con simbolos de ejecuciones terminadas
de Doom USB, Doom guest, IWAD y audio pair. Conserva el ELF arrancable, la
ESP de QEMU, los informes, capturas y WAV. Omite los bancos sin informe QEMU
valido, los citados en el repositorio y los tres ultimos de cada familia,
ademas de los tres ultimos con informe. Comprueba el SHA-256 de la imagen
conservada antes de ofrecer sus intermediarios. Agregar `-Apply` solo con
los bancos detenidos. No borra directorios en este modo.

Para reiniciar las salidas compiladas sin borrar las fuentes ni dependencias
offline, usar los bancos de mantenimiento descritos en
[gestion de build](../Doc/Mantenimiento/README.md#reinicio-profundo-de-build-sin-perder-fuentes).
