# BMO-X2_R. Aislamiento de entrada y tablas de E/S

[Plan de maduracion](../Mantenimiento/MADURACION.md) | [Criterios de cierre](CIERRE-V1.md)

Los avances mantienen el candidato unified en 0.1 QEMU. El coste
adicional en el kernel es 0 B. Los ELF de laboratorio, el ABI y las
cuotas de Ring 0 conservan su identidad. Se mantienen los dos bloqueos
de cada corte. No se escribe en la placa ni se modifica EFI.

## 0.2.1. Cambio de un miembro durante la sesion

El [banco del grupo](../../tools/input/group02.py) repite cinco veces el
arranque de [usb16](../Metal/SONDA-16.md) con el mismo ELF, lector y driver.
El controlador virtual directo 00:05.0 atiende el teclado. En cada pausa
de WAIT, qtest retira solo el bit BME de un miembro virtual distinto, de
07h a 03h. Se cotejan los 4096 bytes de la pagina ECAM modificada, las
huellas de los otros miembros y el orden de escrituras. El invitado
solo escribe el Command del controlador directo.

| Miembro virtual modificado | Segundo inventario | Permisos finales |
|---|---|---|
| Puerto 00:06.0 | KB! | 0 |
| Funcion 01:00.0 | KB! | 0 |
| Funcion 01:00.1 | KB! | 0 |
| xHCI 01:00.3 | KB! | 0 |
| Funcion 01:00.4 | KB! | 0 |

En cada [ejecucion](../../Reports/group02.json), los doce acuses y el
recibo 64 preceden al segundo recorrido. Se conserva solo un inventario
completo. El cambio bloquea la continuacion aunque quite un permiso.
Las hojas de usuario y E/S y la copia de las hojas quedan a cero.
Cinco intercambios de capturas entre miembros se rechazan en HOST.

Verde Q35 para la deteccion. Rojo para conceder B al driver en el Ryzen.
Faltan la prueba integrada de doce CPU y la propiedad o aislamiento de
la rama. Ver el [alcance de las fotos](../../Reports/phase02.json).

## 0.2.2. Identidad por procesador y acuses previos

El [banco por CPU](../../tools/input/cpu02.py) usa el mismo ELF usb16
y el mismo lector del banco de grupo. Cada fallo se introduce una sola
vez en una palabra de estado, con la VM detenida durante la espera del
lector. Los procesadores y los cinco miembros de la rama siguen presentes.
El fallo simula una mascara incoherente, sin desconectar una CPU real.

| Cambio en la VM | Arranques | Resultado en la traza |
|---|---:|---|
| Falta la identidad del BSP | 1 | Los once AP acusan. La comprobacion final impide sellar |
| Falta la identidad de un AP | 11 | Solo los otros diez AP acusan. Expira la espera |
| Aparece una identidad adicional | 1 | Los once AP acusan. La mascara final impide sellar |
| Acuse previo de un AP | 11 | Se deniega antes de iniciar otra ronda |
| Sello previo sin orden de baja | 1 | Se deniega antes de iniciar otra ronda |

Las [25 capturas](../../Reports/cpu02.json) terminan en K! con el recibo
64, el bit de aborto, un unico inventario y cero permisos. El verificador
exige las identidades de cada acuse, el cierre del canal, las hojas vacias
y el lector intacto. En HOST se rechazan 25 intercambios de casos. El
bit cero de remote_done inicia la ronda y nunca se inyecta como acuse.
QEMU advierte una limitacion SMT del modelo AMD virtual.

En el Ryzen, el [cotejo de HOST](../../Reports/phase02.json) conserva
por separado el orden MADT (pares y despues impares) y el orden CPUID
del proceso (0 a 11). Se cotejan las mascaras, el BSP y el BME de la
sonda 10 con las referencias de topologia y el inventario del grupo.
Se rechazan 16 alteraciones. El cotejo en vivo solo lee MADT y CPUID.
Las condiciones PCI provienen de capturas anteriores. Sigue faltando
un solo arranque del candidato en placa que acredite ambas condiciones.

## 0.2.3. Ruta INTx antes y despues de la retirada

El [banco de rutas](../../tools/input/route02.py) conserva el ELF usb16.
En cada arranque captura MADT, el mapa de interrupciones del kernel, la
topologia QMP, la cabecera PCI del controlador directo y el inventario
ECAM de los cinco miembros de B antes y despues de la retirada. Coteja
el BSP y los once AP con la traza y el estado de las tablas. Se exige
el mismo lector y el mismo recibo 64. Coste adicional en Ring 0 de 0 B.

| Q35 | Controlador directo | Puerto B | xHCI de B | Final |
|---|---:|---:|---:|---|
| Sin cambio | 10 | 11 | 11 | KZ, dos inventarios |
| Cambio de linea del puerto | 10 | 11 a 10 | 11 | KB!, segundo recorrido interrumpido |
| Cambio de linea del xHCI | 10 | 11 | 11 a 10 | KB!, segundo recorrido interrumpido |

Son los campos Interrupt Line en decimal. Los tres dispositivos declaran
INTA. Una escritura del banco en la VM detenida cambia solo ese byte
en cada caso negativo. No se fuerza una interrupcion. El cotejo de la
configuracion no demuestra entrega efectiva. El driver usa 00:05.0.
USB B permanece denegado incluso cuando las dos lecturas coinciden.

En los [tres casos](../../Reports/route02.json), la rama virtual conserva
BME en los cinco miembros y ACS sin acreditar. Las funciones 0, 1 y 4
carecen de estado de pendientes conocido. Los doce acuses preceden al
segundo recorrido. No quedan permisos al final. Se rechazan 16 controles
de HOST, incluidas tres alteraciones de MADT con suma valida.

El cotejo en vivo del Ryzen vuelve a leer CPUID, MADT, inventario PCI
y tablas ACPI, incluida la DSDT. GP13 mantiene cuatro GSI candidatos
37, 38, 39 y 36. Sigue sin confirmarse el pin fisico. La posicion de la
funcion, la linea de Q35 y el numero de interrupciones que asigna Windows
no seleccionan un GSI. Los datos de BME fisico son de sondas previas.

La FAT32 BMO-X2 conserva el menu de la sonda 14. La retirada con el
driver activo y la propiedad del grupo siguen sin demostrarse en un
unico candidato fisico. Mantener el bloqueo de instalacion y DMA.

## 0.2.6. Retirada por parejas de hilos

El [banco SMT](../../tools/input/smt02.py) cruza las seis parejas
de CPUID en HOST con los identificadores APIC, socket, nucleo e hilo de
QMP antes y despues de cada retirada. Mantiene el mismo ELF usb16,
lector y driver. En WAIT se detiene la VM y se cambia una sola palabra
de su memoria privada. Las doce CPU virtuales siguen presentes.

| Escenario | Casos Q35 | Resultado exigido |
|---|---:|---|
| Control sin inyeccion | 1 | Once AP acusan, el BSP sella y se completan dos inventarios |
| Faltan los dos bits de un nucleo | 6 | Solo acusan los AP con identidad presente. Aborto |
| Solo pares, solo impares o solo BSP | 3 | Cinco, seis o cero acuses de AP. Aborto |
| Dos acuses previos de un mismo nucleo | 5 | Sin ronda nueva. Aborto antes del segundo inventario |

El bit cero de la palabra de cierre ordena la baja. Nunca se escribe
desde el ensayo. Por eso los acuses anteriores solo se prueban con
las cinco parejas que no incluyen al BSP. Cuando falta la identidad
del BSP, la orden local sigue siendo distinta de un acuse secundario.

En las [15 capturas](../../Reports/smt02.json) se cotejan el recibo 64,
la baja del canal, los handles a cero, el borrado de las hojas de usuario
y de E/S y el inventario de USB B. Cada acuse exige que el AP detenido
conserve en RBX su identidad, RDI al final de nueve entradas, RCX a cero
y RAX igual a CR3. El verificador contrasta en el ELF el tramo que
comprueba identidad, recorre las entradas, recarga CR3 y publica el bit.
Se rechazaron 34 alteraciones, incluidos ocho cambios de ese tramo.

Una primera traza de core_4 contenia avisos de parada de bloques TCG
intercalados con acuses repetidos. Se rechazo y se repitio el arranque
completo. No se deduplican acuses para aceptar una traza ambigua.
Q35 advierte de la limitacion SMT del modelo. El ensayo mide la respuesta
del protocolo a mascaras incoherentes. No desconecta nucleos ni mide
rendimiento fisico. El driver opera unicamente sobre el xHCI virtual
directo. El grupo B sigue sin entrega.

## 0.3.1. Cobertura de RID y baja del dominio

El [auditor de HOST](../../tools/phase03.py) contrasta las huellas IVRS y
MCFG del inventario con la captura PCI. Cuenta cada origen una vez en
la union, aunque un alias se solape con el rango directo. Conserva el
destino 00A5h y los origenes especiales. Para modelar la denegacion no
presupone que se pueda omitir una entrada por estar fuera de MCFG.

- Inventario observado de 42 RID en las tablas de referencia.
- Rango directo 0008h a FFFEh y 256 origenes de alias FF00h a FFFFh.
  Hay 255 solapamientos. La union con el inventario contiene 65531 RID.
  Los huecos 0003h a 0007h se conservan sin derechos.
- Se construyen y releen en memoria de Python las 65536 entradas privadas
  de 32 B, con el bit V y sin permisos. El barrido conservador necesita
  512 paginas en los cuatro repartos. No se publican las tablas.

| Segmentos modelados | Solo observados | RID de la union fuera de esas tablas | Cobertura completa |
|---|---:|---:|---:|
| 1 | 348 KiB | 54400 | 2048 KiB |
| 2 | 352 KiB | 54272 | 2048 KiB |
| 4 | 360 KiB | 54016 | 2048 KiB |
| 8 | 144 KiB | 60928 | 2048 KiB |

Los 144 KiB de usb13 cubren el inventario observado bajo el modelo de
ocho segmentos. La [sonda 14](../Metal/SONDA-14.md) registro uno seleccionado.
Los 2 MiB son el coste de representar explicitamente todos los indices
de este modelo. No establecen un minimo universal ni amplian la cuota.
Falta demostrar que se pueden excluir rangos de forma segura en la placa.

El [informe](../../Reports/phase03.json) contrasta la retirada ya medida
de usb16 con su propia raiz, marco, DTE, hoja temporal, orden de Command,
invalidacion y recibo. Las variantes de usb13 se identifican por sus
huellas independientes y comprueban recibo ausente, recibo caduco y
transacciones pendientes. Se rechazan 22 controles de HOST. No se
suman arranques para acreditar drenaje fisico. Los permisos permanecen
vacios y la programacion de AMD-Vi fisico sigue bloqueada.

## 0.2.7. Fallos simultaneos de CPU y PCI

El nuevo [banco conjunto](../../Reports/combo02.json) arranca cuatro
veces el mismo ELF usb16, con el driver directo original, doce CPU y
lector intacto. En WAIT el banco Q35 introduce una alteracion acotada
de identidad o acuse y una del inventario PCI, solo en memoria o ECAM
de la VM detenida. El fallo de CPU prevalece: cierre K!, un inventario,
cero handles, mapas temporales vacios y ninguna reapertura. Se cotejan
los bytes de los cinco miembros, el orden de PCI, recibo 64, acuses y
registros de los AP. Se rechazan 32 controles cruzados y mutaciones
de recibo, sello, segundo recorrido, concesion y reapertura.
No se autoriza ninguna rama fisica. Coste Ring 0: 0 B.

## 0.3.2. Arena de reserva completa

El [contrato](ARENA-DTE-03.md) y el [informe](../../Reports/dte-arena03.json)
modelan las 512 paginas de DTE en RAM sintetica para 1, 2, 4 u 8 segmentos.
Se verifican todas las entradas, el rango, los solapes y la identidad
de un recibo abstracto de reutilizacion. Se rechazan 54 casos negativos.
Sin reserva real, sin programacion de AMD-Vi, sin drenaje acreditado.
Coste Ring 0 actual: 0 B. La reserva externa fisica de 2 MiB requiere
decision y contrato del propietario; no se amplia el perfil usb13.

## Reproduccion

- `python -B -m tools combo02 --review` verifica los cuatro casos conjuntos.
- `python -B -m tools dte_arena03 --review` coteja el modelo HOST.
- `python -B -m tools smt02` ejecuta las 15 VM. Con `--review`
  reconstruye el ELF y revisa las capturas y los 34 controles.
- `python -B -m tools route02` arranca las tres VM. Con `--review`
  reconstruye y verifica contra las capturas sin iniciar las VM.
- `python -B -m tools metal_status --live-host --media A:/` coteja el
  inventario actual y lee la EFI de BMO-X2 sin escribir. El codigo 2
  mantiene el bloqueo de la 0.2. Confirmar antes la letra del volumen.
- `python -B -m tools cpu02` ejecuta las 25 VM. Con `--review` reconstruye
  el ELF y comprueba las muestras guardadas. Para contrastar otra vez
  MADT y CPUID en el Ryzen usar `python -B -m tools phase02 --live-cpu`.
- `python -B -m tools group02` ejecuta las cinco VM. Con `--review`
  reconstruye el ELF y coteja las muestras guardadas sin arrancar.
- `python -B -m tools phase02` y `python -B -m tools phase03` revisan
  informes independientes. El segundo usa datos previos de QEMU y memoria
  privada de HOST. Con `--require-metal` ambos devuelven 2 por los bloqueos.
- `python -B -m tools review_ring0` incluye ambos avances y los perfiles
  de origen. Solo `--record` sustituye el informe del banco respectivo.
