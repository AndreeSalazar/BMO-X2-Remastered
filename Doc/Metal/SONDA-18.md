# Sonda 18. Doble lectura del candidato GSI 39

Elegir **10 - SONDA 18 - GSI 39 - sin entrega** en el menu de BMO-X2.
Desde la primera opcion son nueve flechas abajo y Enter. Fotografiar el
panel completo incluso si la fase es distinta de 09. El panel se detiene.
No hace falta cambiar el firmware. La opcion 9 conserva la [sonda 17](SONDA-17.md).

## Medio preparado

Se validaron las once huellas del menu 17 en la FAT32 BMO-X2 y se
verifico el respaldo local `build/backups/efi17-b611a90`, incluido
el `entry.elf` ajeno al menu. Se agrego `EFI/BMO-X2/gsi18.elf` y
se anadio la opcion 10 al final de `EFI/BMO-X2/limine.conf`.
Tras releer las doce huellas se repitio la seleccion en una copia
de Q35. La foto de placa se recibio el 27 de diciembre de 2026.

## Que comprobar en placa

| Fila | Referencia hexadecimal del Ryzen |
|---|---|
| FASE PERFIL | 00000009 00000001 |
| B RID IRQ | 00002B03 00002703 |
| RTE B LO HI | 00010000 00000000 en la [lectura anterior](../../Reports/metal-e8fa91a.json) |

El 27 hexadecimal vale 39 decimal y el 03 identifica INTC. La tabla
GP13 de la DSDT da 37, 38, 39, 36. Para el IOAPIC 14 de base GSI 24
corresponde el indice 15 y los selectores 2E y 2F. La muestra anterior
es solo una referencia. No atribuirla a las sondas 17 ni 18.
Ese calculo usa la rama APIC AR14. La rama PIC PD14 referencia LNKH.
La [lectura de ambas ramas](../CPU/RYZEN.md) no determina cual se
selecciono en el arranque ni acredita exclusividad de la interrupcion.

La [rutina](../../kernel/metal/irq.inc) toma baja, alta y baja, vuelve a
validar el modelo y el pin por ECAM de solo lectura y toma alta, baja y
alta. Exige el selector calculado, dos muestras iguales, mascara puesta
y bits de entrega pendiente y Remote IRR a cero. Solo selecciona registros
y restaura IOREGSEL antes de comparar. No escribe IOWIN, PCI ni AMD-Vi.
La fase 08 en Ryzen puede mostrar la primera lectura sin confirmar la
segunda. No usarla para aprobar el ensayo.

La fase 09 comprueba esas condiciones puntuales. Siguen pendientes la entrega
real de INTx, la propiedad del grupo y el drenaje. No se concede DMA, no
se inicia el driver y se conserva el BME heredado. Esta imagen de inventario
es independiente del ensayo de doce CPU. La 0.2 integrada sigue bloqueada.

## Banco reproducible

- `python -B -m tools gsi18` reconstruye dos veces y ejecuta los
  [17 casos Q35](../../Reports/gsi18.json). La [captura](../../Reports/gsi18.png)
  usa perfil 0, rama A y GSI 10 virtual. El banco incluye los paquetes
  de prueba de la DSDT, pin e indice incorrectos, mitades distintas y
  mascara ausente. No simula un arranque de la placa.
- `python -B -m tools gsi_menu --review` revisa el contrato del ELF,
  los [sitios](../../kernel/metal/gsi18-sites.json), la captura y la
  [seleccion manual](../../Reports/gsi18-menu.json). El perfil gsi18 usa
  3945 B criticos y 32768 B de datos. El control de escritura a IOWIN se
  aplica al ELF en memoria del verificador, nunca se arranca esa variante.
- `python -B -m tools gsi_menu --source A:/` prueba una copia en Q35.
  `python -B -m tools gsi_menu --media A:/` coteja doce huellas.
  `python -B -m tools metal_status --live-host --media A:/` conserva
  salida 2 por el bloqueo de la 0.2 integrada.

## Observacion en placa del 27 de diciembre

Se cotejaron las doce huellas del menu en A: tras el arranque.
La foto remitida por el propietario muestra fase 09 perfil 01,
RID 2B03, IRQ 2703 y ambas RTE 00010000 00000000.
B tiene cinco miembros, cinco ACS sin acreditar y dos BME heredados.
El panel termina FIN / RAMA COMPARTIDA y CERO CONCESIONES DMA.
La [transcripcion](../../Reports/metal18-observation.json) no sustituye
al archivo de foto original: la transferencia local no pudo completarse.
No promover ni llamar entrega IRQ a esta lectura. No se cambia 0.2.
