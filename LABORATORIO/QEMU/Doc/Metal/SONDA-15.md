# Sonda 15. Retirada e inventario de USB B en un arranque Q35

[CORE](../Arquitectura/CORE.md) | [Evidencia](../../Reports/usb15.json) | [Sitios](../../kernel/input/usb15-sites.json)

## Alcance

Estado QEMU. Un solo ELF de laboratorio con los clientes de usb12 y
usb13 sin cambios. El driver de Ring 3 necesita retirar su dominio aunque
exista un segundo controlador en un grupo compartido. Solo el xHCI virtual
directo de 00:05.0 recibe la hoja de E/S. Los once AP cargan la raiz y
participan en la barrera. Solo el BSP ejecuta los clientes.

El inventario representa las cinco posiciones de [USB B](USB-B.md).
No reproduce los identificadores AMD ni el bus 2Bh. El puerto de Q35
conduce al bus 01. La sonda exige el hipervisor, el modelo virtual,
doce identidades MADT y una rama exacta. No hay instalador para la placa.

| Bit | Funcion Q35 | Modelo | Clase | Command | INTx (pin y linea) |
|---|---|---|---|---|---|
| 100h | 00:06.0 | 1B36:000C | 060400h | 0007h | 010Bh |
| 001h | 01:00.0 | 1B36:0005 | 00FF00h | 0007h | 00FFh |
| 002h | 01:00.1 | 1B36:0005 | 00FF00h | 0007h | 00FFh |
| 008h | 01:00.3 | 1B36:000D | 0C0330h | 0007h | 010Bh |
| 010h | 01:00.4 | 1B36:0005 | 00FF00h | 0007h | 00FFh |

El [recorrido NASM](../../kernel/input/branch15.inc) comprueba tipo de
cabecera, clase, modelo, buses del puerto, BAR del segundo xHCI, mascara
11Bh y ausencia de las otras 252 funciones del bus. Guarda cinco pares
Command e INTx. Se exige igualdad en la segunda lectura. El inventario
[PCI](../../kernel/input/pci.inc) valida tambien la funcion directa, sus
hermanos ausentes, el puerto y la cobertura del bus 01 en las dos
descripciones IVHD. Rechaza alias y rangos inesperados.

El [banco](../../tools/input/usb15.py) lee por QMP las cinco paginas
ECAM de Q35 en dos pausas. Contrasta los pares con la memoria de la sonda
y compara las huellas de las paginas. BME heredado en los cinco miembros
(11Bh). En el puerto ACS anuncia 005Fh con control cero. Falta aislamiento
en el conjunto. Puerto y xHCI sin Transactions Pending en las muestras
y sin FLR anunciado. Los otros tres carecen de estado PCIe legible (13h).
Una muestra sin pendientes no acredita drenaje.

## Orden y coste

1. Antes de escribir Command, leer el puerto y los 256 selectores.
   El firmware ya ha configurado PCI. Se separan sus escrituras por la
   entrada en el ELF. Solo se permiten 0402h, 0006h y 0400h en 00:05.0.
2. Con teclado y raton activos se observa 0FFFh de entrada y cero acuses
   de retirada. Desconectar el teclado virtual y conectar uno USB 1
   provoca la salida del driver original. Se exige el recibo 64 tras
   retirar la unica hoja DMA virtual y desactivar el bus maestro directo.
3. El BSP recarga CR3. Cada AP verifica las seis hojas retiradas, recarga
   CR3 y acusa una vez. Solo despues del sello 1FFFh y con la hoja de
   E/S a cero se permite volver al recorrido. El lector conserva su RX
   y el diario de la primera generacion. El intento de reinicio termina
   tras el inventario, sin reset ni reapertura DMA.
4. Exigir KZ, doce CPU detenidas, cero handles y tablas de usuario y de
   E/S vacias. Contrastar CR0.WP, EFER.NXE, raiz, permisos, las dos
   cargas RX y la tabla DTE en ambas pausas. Las lecturas de ECAM del
   anfitrion quedan fuera de las dos ventanas de traza del invitado.

El [contrato](../../tools/input/branch15_contract.py) coteja las
instrucciones enlazadas. 4094 B criticos y 4032 B auxiliares, 8126 B RX.
El recorrido y sus entradas ocupan 411 B. Datos 57344 B, incluida una
pagina DTE. El estado nuevo ocupa 24 B dentro de la pagina existente.
BSP con IF y DF a cero. Cada llamada a pci_read usa 8 B sin anidacion.
Se sustituye el reset por la segunda lectura y se cierra ante perdida del
lector. Los perfiles anteriores conservan sus ELF y la recuperacion propia.

## Reproduccion y limites

- Ejecutar `python -B -m tools usb15` para reconstruir dos veces y arrancar
  seis veces con OVMF. `--review` verifica lo guardado sin arrancar.
  Solo `--record` sustituye el informe. Ningun modo cambia el candado.
- Verde QEMU para el recorrido y los cinco rechazos sin escrituras PCI
  del kernel ni actividad AMD-Vi de dominio. Se prueban funcion extra,
  hermano ausente, modelo distinto, puerto ausente y once CPU.
  En HOST se altera un byte de cada modulo y diez copias de la evidencia.
- Amarillo para la estabilidad fuera de este Q35. El modelo de CPU advierte
  limitaciones de SMT. La traza no acredita entradas previas en cada TLB.
- Rojo para conceder B, activar DMA fisico o congelar. Una pagina DTE no
  cubre los RID del bus 01. El controlador directo y la rama observada
  son distintos. No se ha retirado DMA de B ni probado aislamiento de
  pares, control del BME heredado o traduccion en el Ryzen. La referencia
  fisica sigue siendo la [sonda 14](SONDA-14.md).
