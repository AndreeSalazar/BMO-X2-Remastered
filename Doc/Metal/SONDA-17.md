# Sonda 17. Doce CPU y dos muestras de USB B

En el menu BMO-X2_R elegir manualmente **9 - SONDA 17 - INTx y 12 CPU - solo lectura**.
Desde la primera opcion son ocho pulsaciones de flecha abajo y Enter.
Fotografiar la pantalla completa, incluso si la fase es distinta de 09.
El panel queda detenido. No requiere cambios de BIOS. La opcion 8 conserva
la [sonda 14](SONDA-14.md). Esta prueba no instala la version integrada.

## Medio preparado

Se cotejaron las diez huellas del menu 14 antes de la actualizacion del
volumen BMO-X2. Se agrego `EFI/BMO-X2/route17.elf` y se anadio la opcion
9 al final de `EFI/BMO-X2/limine.conf`. Las once huellas leidas despues
coinciden con el [menu verificado](../../Reports/ryzen-route-menu.json).
Se repitio la seleccion en una copia del medio actualizado bajo Q35.
Se conserva localmente el respaldo en `build/backups/efi14-86baba7`.

## METAL en Ryzen 5 5600X

La [foto original](../../Reports/metal-86baba7.png) y el
[registro](../../Reports/metal-86baba7.json) corresponden a un arranque
visual. Se cotejaron las once huellas del medio despues del arranque.
Fase 09, MP y bajas 0FFF, doce acuses de la pagina privada, error cero.
Las dos pasadas coincidieron en los 257 selectores. Grupo 011B, BME
heredado 0108 en 00:08.1 y 2B:00.3, ACS sin acreditar 011B, pendientes
y desconocidos cero. USB B permanece denegado. Sin prueba de drenaje.

El xHCI indica 03FF (INTC) y el puente 01FF (INTA). Ninguna Line FF
identifica una entrada. Al cruzar INTC con GP13, paquete AR14 de la
DSDT de HOST, resulta el candidato 39. El arranque 17 no lee la RTE.
La [sonda 18](SONDA-18.md) comprueba la entrada por separado.

## Alcance

La sonda de placa conserva la retirada de una pagina privada de CPU de
la [sonda 08](SONDA-08.md). Tras los doce acuses, el BSP lee el puerto
00:08.1 y los 256 selectores del bus 2B. Solo admite las funciones
0, 1, 3 y 4 esperadas. Exige dos pasadas con las mismas mascaras y
las mismas parejas Pin y Line del puerto y del xHCI. La ventana ECAM
es de solo lectura, UC y NX. Se elimina antes de restaurar CR3.
No se escribe PCI ni AMD-Vi, ni se inicia un driver. No se hace reset.
Un dispositivo con BME heredado podria seguir activo.

El [contrato](../../kernel/manifest.json) ryzen_route declara 3825 B
criticos, 349 B del panel y 49152 B de datos. El panel se ejecuta solo
con la raiz del cargador en la pagina 14. En la raiz privada el indice
13 se reserva para ECAM. Los [sitios del ELF](../../kernel/usb_b/route17-sites.json)
recogen escrituras, instrucciones especiales, referencias y saltos. Los
limites del inventario y los accesos se verifican en el ELF enlazado.

## Lectura de la foto

Todos los numeros se muestran en hexadecimal. Para interpretar el grupo
exigir fase 09, los doce acuses y codigo final cero. En fase 08 solo hay
un diagnostico parcial. Separar cada palabra de ocho cifras en dos grupos
de cuatro cuando la fila tenga dos campos por palabra.

| Fila | Izquierda | Derecha |
|---|---|---|
| MP LISTOS | Identidades MP | CPU listas |
| FASE ACUSE | Una ronda | 0000000C para doce acuses |
| BAJA ERROR | 00000FFF para las doce bajas | 00000000 sin error |
| GRUPO X BME | 0000011B para los cinco miembros | Pin y Line de xHCI en la mitad alta, BME en la baja |
| ACS P B ND | ACS sin acreditar arriba y pendientes abajo | Pin y Line del puente arriba y estado desconocido abajo |
| VISTOS COD | 00000101 para 257 selectores | Cero al coincidir ambas pasadas |

En las mascaras, bit 8 para el puerto y bits 0, 1, 3 y 4 para los hijos.
Si falta Device Status o es ilegible se marca incertidumbre y ACS sin
acreditar. El criterio ACS comprueba 001Dh en capacidad y control.
Los registros Pin y Line son dos bytes, primero Pin. Pin 00 significa
sin INTx anunciado. Valores 01 a 04 indican INTA a INTD y un valor mayor
detiene la lectura. La Line no confirma un GSI. Cotejar el pin con las
cuatro candidatas GP13 de la DSDT y verificar la ruta por separado.
La igualdad de los recorridos no concede propiedad ni demuestra drenaje.

## Reproduccion

- `python -B -m tools route17` reconstruye dos veces y ejecuta los 28
  casos de [Q35](../../Reports/ryzen-route.json). Con `--review` coteja
  el informe y las huellas sin arrancar. Se rechazan 34 cambios del ELF.
- `python -B -m tools route_menu --source A:/` con el menu 17 lee el medio y prueba en
  una copia de Q35 la [seleccion manual](../../Reports/ryzen-route-menu.json).
  La copia con datos de laboratorio llega a 09. El ELF de placa en Q35
  rechaza la ventana ajena en fase 08 con motivo 70 tras los doce acuses.
  Solo el ELF de placa puede aparecer en la opcion 9.
- `python -B -m tools route_menu --review` coteja el menu historico.
  Para el medio con la opcion 10 usar `python -B -m tools gsi_menu --media A:/`.
  Confirmar la letra del medio. `python -B -m tools metal_status --live-host --media A:/`
  conserva el codigo 2 mientras la 0.2 integrada siga bloqueada.

La [captura del banco](../../Reports/ryzen-route.png) procede de QEMU
con la tabla de laboratorio. No es una foto del Ryzen.
