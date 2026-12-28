# SQGrafo para BMO-X2_R

Desde la raiz del repositorio, ejecutar `python -B SQGrafo/sync.py`.
Lee la memoria, actualiza el analisis y muestra las marcas y eventos recientes.
Para sustituir el paso activo, usar por ejemplo

```powershell
python -B SQGrafo/sync.py --next "Revisar las identidades APIC del candidato" --path Doc/Arquitectura/CIERRE-V1.md
```

SUPER GRAFO exige memoria fuera de la carpeta analizada. El programa usa
el ejecutable release o portable de la carpeta hermana SUPER GRAFO.
Guarda en la carpeta hermana SQGrafo/BMO-X2_R la base SQLite (memoria),
el indice reutilizable (cache) y estado.json con la revision, el estado de
Git, las alertas y el cierre registrado. Las consultas directas sin estas
variables de entorno usan otra memoria. No guardar secretos ni codigo en marcas.

En esta copia, .git/hooks/post-commit ejecuta la sincronizacion con --quiet.
Se puede probar con `git hook run post-commit`. Es local a este repositorio.
No hay proceso residente. Los cambios sin commit se recogen al sincronizar.
Si falta el programa o el indice esta incompleto, se conserva el ultimo
estado.json. Comprobar la fecha y el commit antes de usarlo. El historial
lo mantiene SUPER GRAFO. Una marca pendiente no acredita una prueba.

## Grupos de impacto

En una memoria nueva, ejecutar una vez `python -B SQGrafo/sync.py --init-groups`.
El [lector de planes](impact.py) crea solo los planes ausentes. Si una
clave ya tiene otros origenes, se detiene sin sustituirlos. La sincronizacion
normal consulta y conserva los grupos en `plan.impact` de estado.json.

- `bmo-02-cpu` sigue remote.inc y los bancos cpu02 y group02.
- `bmo-02-smt` sigue remote.inc, las parejas SMT y el banco de retirada usb16.
- `bmo-02-route` sigue branch15.inc, el banco de rutas y metal_status.
- `bmo-02-probe17` sigue observe.inc, el banco de la sonda 17 y su menu.
- `bmo-02-probe18` sigue la foto 17, el lector del IOAPIC, el banco 18 y su menu.
- `bmo-03-dte` sigue el analisis de tablas en HOST.

Cada mapa usa profundidad dos. Una marca desactualizada o sin huella
exige revisar el grupo y sus pruebas. Un mapa parcial, una marca sin
evidencia o una version antigua sin grupos dejan constancia del error en
`plan.impact_error`. Los informes y la verificacion del ELF siguen
siendo la referencia. El gancho no marca grupos como verificados.

## Plan de versiones

`python -B SQGrafo/plan.py` muestra los bloqueos por corte y comprueba
enlaces relativos en linea de los Markdown del arbol de trabajo. Omite
URL, anclas y referencias fuera del repositorio. Un enlace roto local
produce un codigo de salida distinto de cero. Cada sincronizacion guarda
el plan del cierre registrado en estado.json. No promueve versiones.

El comando tambien muestra los margenes critico y auxiliar de unified,
parked, usb12, usb13, usb15 y usb16. [El control de coste](budget.py) cruza los informes
Q35 con el manifiesto, las cuotas y los intervalos de los modulos.
Una discrepancia detiene el plan. Para reconstruir los ELF y revisar una
posible ampliacion, seguir el [presupuesto de la 0.2](../Doc/Arquitectura/PRESUPUESTO-02.md).

[Decisiones y criterios de maduracion](../Doc/Mantenimiento/MADURACION.md)

## Verificacion

- `python -B -m SQGrafo.progress --history` coteja los [avances por etapa](../Doc/Arquitectura/AVANCES.md)
  con las revisiones locales de Git. La sincronizacion solo coteja la copia
  de trabajo y guarda las referencias vigentes o el error en el plan.
- `python -B -m unittest discover -s SQGrafo` prueba el guardado en un directorio temporal.
- `python -B -m SQGrafo.check_link` prueba el ultimo byte permitido y el primero rechazado en cada carga RX de usb13.
- `python -B -m tools closure --self-test` revisa alcance y negativos de inventario.
- `python -B -m tools closure` reconstruye el candidato y compara la evidencia.
- `python -B -m tools apps_bench --primary` prueba el escritorio Q35.

La sincronizacion hace tres consultas de continuidad, una al catalogo y
una por plan existente. Actualizar el paso usa otra consulta. No cambia
bytes de Ring 0, permisos ni estados de metal.
La ruta de cierre se mantiene en [CIERRE-V1](../Doc/Arquitectura/CIERRE-V1.md).
## Limpieza por evidencia Git y SHA-256

SUPER GRAFO ofrece la consulta de solo lectura fantasmas: cruza indice,
referencias lexicas y tiempo Git. No equivale a demostrar que algo sobra.
En BMO, 174 candidatos (3,02% del peso indexado) requieren revision;
se conservan todos los archivos de fuente por defecto.

Banco temporal: usar desde la raiz, sin QEMU activo:

    powershell -File tools/maintenance/clean-runs.ps1 -Duplicates

El modo anterior solo informa. Agregar -Apply para retirar copias
identicas SHA-256 del mismo archivo relativo en siete familias concretas,
dentro de build/host; conserva las dos ejecuciones recientes, las
referenciadas por Git y las de menos de tres minutos. No toca fuentes,
backups, Reports, ni bitacoras; conserva al menos una copia por hash.
No usar para paquetes del usuario. El recibo detallado local es
build/host-cleanup-report.json; el corte aplicado se resume en
Reports/Mantenimiento/maintenance-duplicates.json. Se mide longitud logica de archivos,
no el espacio fisico del volumen ni madurez del codigo.

## Inventario y gobierno de carpetas

- `python -B -m SQGrafo.audit_tree`: todos los archivos versionados por
  familia, longitud logica y rutas ausentes.
- Agregar `--build` para medir los artefactos locales de build sin seguir
  enlaces. Agregar `--graph` para cotejar con SUPER GRAFO y Git.
- `python -B -m SQGrafo.audit_tree --index`: catalogo Markdown de todos
  los recibos e imagenes versionados. [Catalogo](../Reports/README.md).
- El indice no elimina ni mueve nada. Los archivos de Reports conservan
  sus rutas para no romper las huellas y referencias de HOST/QEMU/METAL.

## Retencion de bancos historicos

`./tools/maintenance/retire-artifacts.ps1` simula; con `-Apply` retira
solamente intermediarios grandes de compilacion y copias EFI iguales al
ELF principal, en Doom USB live, audio-pair, Doom IWAD y Doom guest.
Requiere informe QEMU y la huella SHA-256 del ELF que se conserva.
Protege al menos tres ejecuciones nuevas, referencias Git, respaldos,
enlaces y ejecuciones de las ultimas 24 horas; no elimina directorios,
informes, capturas, trazas, fuentes ni WAD.

El recibo detallado local es `build/host-retention-report.json`; cada
copia EFI tiene ruta original y ELF retenido del mismo hash. Para repetir
una ejecucion antigua se puede copiar ese ELF a su ruta original previa
comprobacion de SHA-256. Los objetos de compilacion se regeneran con el
banco correspondiente. El resumen versionado es
[retencion 2026-12-28](../Reports/Mantenimiento/maintenance-retention-20261228.json).

## Organizacion de la carpeta

Las pruebas unitarias viven en `SQGrafo/tests`; las funciones de trabajo
viven en la raiz de SQGrafo. Los recibos de limpieza estan separados en
`Reports/Mantenimiento`. Ver [reglas de gestion](../Doc/Mantenimiento/README.md).
