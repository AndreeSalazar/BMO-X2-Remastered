# Sonda 16. Retirada sin reapertura ante cambios de USB B

[Informe Q35](../../Reports/usb16.json) | [CORE](../Arquitectura/CORE.md) | [Estado 0.2](../../Reports/phase02.json)

## Problema y decision

El driver xHCI y el lector deben perder la autoridad antes de esperar a
los demas hilos. En la [sonda 15](SONDA-15.md), una parada durante la
espera precedia al borrado del canal. La segunda lectura de B llegaba
despues de renovar RX y antes de la limpieza terminal. Una parada no
equivale a borrar un permiso. Se conserva el ELF de la 15 para comparar.

En usb16 se elimina la segunda generacion. El xHCI directo 00:05.0 del
banco Q35 sigue siendo el unico con una hoja DMA virtual. Los mismos
clientes de Ring 3 ejecutan una sola sesion en el BSP. La rama B virtual
solo se lee. La prueba no concede el xHCI compartido al driver.

## Orden comprobado sobre la imagen

1. Con el recibo de retirada, el BSP ya retiro el acceso PCI del driver,
   sus seis hojas y la hoja de E/S. Borra domain_handle y recarga CR3.
   [El cierre](../../kernel/input/lifetime.inc) cancela la espera, borra
   los cuatro campos del canal, las seis hojas guardadas y las nueve
   entradas de usuario. Recarga CR3 antes de iniciar la barrera.
2. [La barrera](../../kernel/input/remote.inc) exige cero acuses previos.
   El BSP publica el bit 0 una vez. Los once AP conservan IF a cero,
   comprueban su propio bit de entrada, verifican las nueve entradas
   vacias, recargan CR3 y acusan. Quedan en HLT. El BSP limita la espera
   a 100000h iteraciones. El bit 31 senala aborto. No autoriza reciclaje.
3. Antes del sello, exigir las mascaras 0FFFh, el recibo 64 y el estado de
   retirada del driver. Solo tras el sello 1FFFh y con hoja DMA vacia se
   inicia el segundo [inventario](../../kernel/input/branch15.inc).
   Un cambio de los valores guardados detiene el recorrido. El sello es
   de CPU y no acredita que el inventario haya terminado.
4. No se ofrece reinicio, segunda hoja ni token nuevo. Incluso en los
   cuatro fallos despues del alta se exigen doce CPU detenidas, cero
   handles, cero entradas de usuario y E/S y cero hojas guardadas.
   Ante acuse ausente la memoria sigue en cuarentena. La tabla vacia
   no demuestra que la CPU sin acuse invalidara su TLB.

## Evidencia de un unico ELF

El [banco](../../tools/input/usb16.py) ensambla y enlaza dos veces. Cada
arranque comprueba los tres archivos de la ESP virtual. Se cotejan
el [contrato de barrera](../../tools/input/remote_contract.py), los
[sitios enlazados](../../kernel/input/usb16-sites.json), las cargas RX,
el lector de 1032 B, el diario, las tablas y registros de control. Se
reconstruye el orden desde TCG, PCI y los recibos de AMD-Vi virtual.

| Caso | Cambio del banco con la VM detenida en WAIT | Resultado Q35 |
|---|---|---|
| retire | Ninguno | KZ, doce acuses y dos inventarios completos |
| command | Bajar BME del xHCI virtual B de 07h a 03h | KB!, sello de CPU y segundo inventario rechazado |
| intx | Cambiar la linea de 01:00.4 de FFh a FEh | KB!, sello de CPU y segundo inventario rechazado |
| lost_ready | Retirar el bit de entrada del AP 11 | K!, 800007FFh, diez acuses remotos y uno local |
| stale_ack | Colocar el bit 1 antes de publicar la retirada | K!, 80000002h, sin ronda ni segundo inventario |

Las cuatro inyecciones usan qtest sobre la VM local antes de retirar el
teclado. Se lee el valor antes y despues. En los dos cambios de PCI se
coteja el unico byte distinto de ECAM, la escritura del banco y la lectura
posterior del invitado. En todos los casos el unico Command escrito por
el CORE es el del controlador directo. Los errores de teclado se provocan
igual que en la 15. Se comprueban cinco rechazos iniciales adicionales
sin escritura PCI del CORE ni alta del dominio. Los controles HOST
incluyen veinte mutaciones de modulo y doce cambios de evidencia.
La identidad duplicada se prueba en HOST y con el contrato enlazado.

## Coste y reproduccion

3821 B criticos, 4032 B auxiliares, 7853 B RX y 57344 B de datos.
El modulo clear_client pasa de 788 a 475 B y remote_start de 322 a
362 B. Se liberan 273 B criticos respecto a la 15. Sin pila nueva en
los AP ni cambios de ABI. El segundo recorrido usa el mismo estado de 24 B.

- `python -B -m tools usb16` ejecuta los diez arranques. Solo `--record`
  sustituye el informe. `--review` revisa la evidencia sin arrancar.
- `python -B -m tools phase02` coteja el alcance de las muestras de
  [10](SONDA-10.md), [14](SONDA-14.md) y 16 con el inventario del Ryzen.
  `--require-metal` devuelve 2 con los bloqueos vigentes. El auditor
  conserva el candidato de [cierre](../Arquitectura/CIERRE-V1.md).
  No admite promocion cambiando una etiqueta.

Verde para estos casos Q35. Amarillo para extrapolar el modelo SMT y
las rutas candidatas de interrupcion. Rojo para instalar esta imagen
en el Ryzen, entregar la rama, iniciar DMA fisico o publicar la 0.2.
La 10 observo doce bajas de ECAM sin driver activo. La 14 observo ACS
incompleto en los cinco miembros y BME heredado en 00:08.1 y 2B:00.3.
Se necesita un mismo candidato fisico con las doce identidades, retirada
y prueba de control exclusivo o aislamiento efectivo de la rama.
