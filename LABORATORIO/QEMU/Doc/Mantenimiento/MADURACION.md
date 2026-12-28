# Maduracion de BMO-X2_R con SUPER GRAFO

**Corte de partida: Ring 0 v0.1 en QEMU. Trabajo activo: 0.2.**
La [linea de llegada](../Arquitectura/CIERRE-V1.md) define los requisitos de Ring 0.
El [informe de cierre](../../Reports/closure.json) identifica el ELF y sus
bloqueos. Una etiqueta Git, un arranque de un juego y la foto de otra
sonda no cambian el estado del candidato.

Los [avances numerados](../Arquitectura/AVANCES.md) separan la 0.2.9 de QEMU y el
estudio 0.3.4 de HOST, con [reserva fisica separada](../Metal/SONDA-19.md). El [banco de aislamiento](../Arquitectura/AISLAMIENTO-02-03.md)
documenta el coste y los controles negativos de cada uno.

## Como retomar el trabajo

Desde la raiz de BMO-X2_R:

```powershell
python -B SQGrafo/sync.py
python -B SQGrafo/plan.py
python -B -m tools closure
python -B -m tools metal_status --live-host --media A:/
```

La sincronizacion actualiza la [memoria local](../../SQGrafo/README.md).
El plan agrupa los bloqueos del informe y comprueba los enlaces Markdown
relativos en linea. No ejecuta QEMU. El cierre reconstruye el candidato.
El ultimo comando coteja CPU, PCI y ACPI de HOST y solo lee el medio.
El codigo 2 mantiene bloqueada la
instalacion de la 0.2. Confirmar la unidad antes de usar esa opcion.

## Versiones de Ring 0

Antes de ampliar la 0.2, revisar el [presupuesto por perfil](../Arquitectura/PRESUPUESTO-02.md).
El plan muestra el espacio libre de cada carga RX. Comparar los bytes
utiles y las paginas reservadas antes de decidir una excepcion.

| Corte | Evidencia requerida | Que impide avanzar |
|---|---|---|
| 0.1 | Reproducir unified, sus dos capturas y los 73 casos | ELF o contrato distinto |
| 0.2 | Doce identidades, retirada por CPU y aislamiento de USB B en una imagen | Acuse ausente, obsoleto o rama compartida sin exclusividad |
| 0.3 | RID y tablas DTE dentro de cuota, drenaje e invalidacion DMA | Memoria reutilizada sin recibo vigente |
| 0.4 | Fuente de IRQ fisica, entrega, acuse, mascara y retorno a WAIT | Confundir el reloj con la fuente o recibir IRQ tras la baja |
| 1.0 | Casos integrados repetidos desde arranque frio en el Ryzen | Falta de identidad del medio o evidencia fisica incompleta |

Los cortes son objetivos de trabajo. Solo el verificador del perfil puede
respaldar un cambio de estado. No crear una etiqueta de entrega al iniciar
un corte. La version del ABI, los contratos de dispositivos y las versiones
de aplicaciones se controlan por separado.

### Siguiente decision de la 0.2

[Topologia y retirada](../Arquitectura/TOPOLOGIA-02.md) distingue el BSP activo de los AP
en reposo. Las pruebas locales con USB y los acuses de la sonda 05 cubren
ELF distintos. La [sonda 06](../Metal/SONDA-06.md) ya reune las doce
identidades y una retirada en [metal](../../Reports/metal-377bee4.json)
con 3404 B RX y 49152 B RW. Queda cerrado el ensayo de CPU sin dispositivos.
La [sonda 07](../Metal/SONDA-07.md) combina la retirada con dos lecturas
del grupo. El [ensayo de placa](../../Reports/metal-65b8eb4.json) confirma
los doce acuses y la denegacion del grupo. Queda demostrar el control
exclusivo o aislamiento y repetir la retirada con servicios activos. La [sonda 08](../Metal/SONDA-08.md)
registro en placa cero pendientes observados y BME heredado en el puente
y el xHCI. Los cinco miembros conservan INTx sin enmascarar en Command. El modelo de
reserva solo vive en el anfitrion. Mantener el grupo sin DMA ni reset hasta demostrar
aislamiento o una concesion exclusiva. La [sonda 09](../Metal/SONDA-09.md)
confirmo en [metal](../../Reports/metal-182a99e.json) doce bajas de la
ventana ECAM de 2B:00.3. BME 108 persiste en la muestra. Falta repetir
la retirada con el servicio activo y control del grupo. La
[sonda 10](../Metal/SONDA-10.md) ensaya dos tareas CPL3 de diagnostico
concurrentes con el cierre, sin entregar el controlador al driver.
El [arranque en metal](../../Reports/metal-839d0ab.json) confirma las
dos tareas y doce bajas sin error. BME 108 sigue presente. La
[sonda 11](../Metal/SONDA-11.md) prueba driver y lector reales en Q35
directo con el BSP. Rechaza la rama compartida. La [sonda 12](../Metal/SONDA-12.md)
comprueba en Q35 la primera retirada con el driver y once AP. La
[sonda 13](../Metal/SONDA-13.md) reserva las 36 paginas para las dos
ramas del Ryzen dentro de su propia cuota. La [sonda 14](../Metal/SONDA-14.md)
mide soporte, configuracion y estabilidad del grupo sin programar la
unidad. La [sonda 15](../Metal/SONDA-15.md) coteja dos inventarios de
B y doce acuses en un arranque Q35 con driver y lector originales. El
driver usa un xHCI virtual separado. B sigue en observacion sin entrega.
La [sonda 16](../Metal/SONDA-16.md) cubre en Q35 cambios entre inventarios
y retirada con acuses ausentes o previos. El [informe de la 0.2](../../Reports/phase02.json)
se comprueba con `python -B -m tools phase02 --require-metal`. El codigo
2 mantiene la 0.2 pendiente mientras falte evidencia del mismo candidato.
La [sonda 17](../Metal/SONDA-17.md) registro doce acuses e INTC en
METAL. El medio con la [sonda 18](../Metal/SONDA-18.md) se coteja con
`python -B -m tools gsi_menu --media A:/`. La opcion 10 comprueba
el candidato GSI 39 sin entrega. Falta el arranque fisico de la 18.
El [banco SMT](../../Reports/smt02.json) prueba el cierre con parejas de
identidades ausentes o acuses anteriores solo en Q35. No cambia la EFI.
El banco combinado 0.2.7 conserva el ELF y rechaza cuatro fallos dobles.
El contrato 0.3.2 de [arena DTE](../Arquitectura/ARENA-DTE-03.md) verifica la reserva
completa en HOST; la reserva separada sigue pendiente de decision.
Falta verificar en placa la traduccion con segmentacion
real, entrega exclusiva y acuses en la misma imagen fisica. En unified
quedan 28 bytes de codigo y 6 del subconjunto critico ya incluido. El
presupuesto de datos Q35 con puente esta agotado. No trasladar esa
excepcion a otro perfil ni sumar coberturas.

### Trabajo de producto en paralelo

Las siguientes versiones de producto son propuestas. No anaden bloqueos
a la congelacion de Ring 0. Cada entrega necesita pruebas propias.

| Propuesta | Resultado de usuario | Prueba adversa |
|---|---|---|
| 0.5 | Recuperar un driver sin perder la otra aplicacion | Perder IRQ y rechazar el handle anterior |
| 0.6 | Guardar y reabrir un documento de Guion tras reiniciar | Interrumpir el guardado y preservar la ultima copia valida |
| 0.7 | Cambiar foco y espacio manteniendo ventanas independientes | Cerrar una ventana durante una edicion en otra |
| 0.8 | Validar audio, red y aceleracion por separado en Ring 3 | Retirar un recurso bajo carga |
| 0.9 | Repetir sesiones largas con identidad de imagen estable | Detectar una fuga o una degradacion entre ejecuciones |

La [propuesta RED MAESTRO](../Ring3/RED-MAESTRO.md) define una ruta de red
en Ring 3, con banco HOST sin sockets y etapas QEMU/METAL independientes.
No modifica los requisitos del cierre integrado ni autoriza DMA fisico.

## DOOM como prueba de integracion

[El primer juego](../Ring3/PRIMER-JUEGO.md) exige colaboracion entre
entrada, temporizacion, memoria y presentacion. Una partida en Q35 permite
probar esa ruta mientras siguen pendientes el almacenamiento, el hardware
fisico y el cierre de otros perfiles.

```powershell
python -B -m tools doom_usb_live --video --clock --autofocus --compositor
python -B -m tools doom_ac97_stress --runs 3
python -B -m unittest tools.doom.doom_ac97_stress_test tools.doom.test_doom_audio_recovery tools.doom.test_audio_route
```

Conservar el report.json de cada corrida en build/host, sus registros y
las huellas de ambos ELF. La prueba de video coteja pixeles y movimiento.
El banco AC97 compara PCM y retirada DMA entre arranques. Un reloj de
juego no mide FPS. Una captura PCM no acredita sonido audible en la placa.

## Criterios para usar SUPER GRAFO

1. Leer retomar y resumen. Comprobar recortes, fecha, commit y cambios
   locales. Revisar cada marca ausente o modificada contra la fuente.
2. Usar arquitectura y contexto para ubicar el consumidor. Consultar
   simbolos y fragmento para aislar la operacion NASM o Rust.
3. Consultar impacto y pruebas_afectadas. Contrastar con el manifiesto,
   las dependencias de ensamblado y [toolchain](../../Reports/toolchain.json).
   Las pruebas internas y los consumidores indirectos pueden quedar fuera.
4. Clasificar cada alerta por perfil. RS-005 requiere comprobar el contrato
   de memoria. ASM-002 puede asumir System V donde existe entrada propia.
   C-001 exige revisar el asignador del banco. Una sospecha requiere
   reproduccion antes de declararla fallo. La ausencia de ciclos detectados
   no garantiza que el grafo este completo.
5. Ejecutar los bancos, cotejar el ELF con NASM y Capstone y actualizar
   solo la evidencia reproducida. Registrar la decision y el siguiente
   paso en SQGrafo. El indice local nunca sustituye al verificador.

### Mejoras pendientes para SUPER GRAFO

- Distinguir perfiles NASM, macros, includes condicionales y scripts de
  enlace. Asociar las etiquetas con desplazamientos reales del ELF.
- Importar diagnosticos de los verificadores mediante SARIF, con huella
  de imagen, herramienta y perfil. Marcar como caducado un informe si
  cambia cualquiera de sus entradas.
- Comparar el impacto previsto con las pruebas que realmente cambian.
  Distinguir fuente de producto, sonda, control negativo y salida generada.
- Evaluar cronologia, comparacion de revisiones y la vista 4D antes de
  usarlas para decidir una eliminacion.

## Limpieza

Un archivo sin enlaces entrantes puede ser un punto de entrada, una
prueba, una fuente incluida por macro o evidencia historica. Revisar Git,
consumidores, rutas de arranque y manifiestos. Conservar los `__init__.py`
de paquetes, licencias, capturas, trazas incluso vacias, respaldos de
EFI y referencias externas al BMO-X2 anterior. Limpiar por ruta comprobada
y volver a ejecutar la revision. No borrar build/host en bloque.
