# BMO-X2_R. Aislamiento de entrada y tablas de E/S

[Plan de maduracion](MADURACION.md) | [Criterios de cierre](CIERRE-V1.md)

Los dos avances mantienen el candidato unified en 0.1 QEMU. El coste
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

## Reproduccion

- `python -B -m tools group02` ejecuta las cinco VM. Con `--review`
  reconstruye el ELF y coteja las muestras guardadas sin arrancar.
- `python -B -m tools phase02` y `python -B -m tools phase03` revisan
  informes independientes. El segundo usa datos previos de QEMU y memoria
  privada de HOST. Con `--require-metal` ambos devuelven 2 por los bloqueos.
- `python -B -m tools review_ring0` incluye ambos avances y los perfiles
  de origen. Solo `--record` sustituye el informe del banco respectivo.
