# Cuando ampliar Ring 0 en la 0.2

[Maduracion](../Mantenimiento/MADURACION.md) | [Regla de Ring 0](../Rule-RING0.md) | [Plan](../../SQGrafo/README.md)

**Decision de diseno.** Conservar el contrato de los perfiles actuales.
Estudiar una ampliacion local cuando un servicio concreto necesite una
operacion privilegiada que ya no quepa. El propietario decide con la medida
del ELF y el caso adverso delante. El objetivo es conservar la comprobacion
que protege al usuario aunque cueste bytes.

## Cuotas vigentes

El [manifiesto](../../kernel/manifest.json) fija 8192 B de codigo RX.
Los 4096 B criticos estan incluidos. La entrada admite 512 B y los demas
modulos hasta 2048 B cada uno. La cuota base de datos RW/NX es 57344 B. Las excepciones
de datos corresponden a la distribucion verificada de cada perfil.

En estos seis perfiles Q35 el [enlazador](../../kernel/input/boot.ld)
separa la pagina critica de la auxiliar. El [verificador de entrada](../../tools/input/input_contract.py)
comprueba ambas cargas, sus destinos y las operaciones privilegiadas.

| Perfil | Critico usado / libre (B) | Auxiliar usado / libre (B) | Total RX (B) | Datos (B) | Paginas DTE incluidas |
|---|---:|---:|---:|---:|---:|
| [unified](../../Reports/unified.json) | 4090 / 6 | 4074 / 22 | 8164 | 69632 | 4 |
| [parked](../../Reports/parked.json) | 4096 / 0 | 4093 / 3 | 8189 | 69632 | 4 |
| [usb12](../../Reports/usb12.json) | 4094 / 2 | 4077 / 19 | 8171 | 57344 | 1 |
| [usb13](../../Reports/usb13.json) | 4094 / 2 | 4077 / 19 | 8171 | 200704 | 36 |
| [usb15](../../Reports/usb15.json) | 4094 / 2 | 4032 / 64 | 8126 | 57344 | 1 |
| [usb16](../../Reports/usb16.json) | 3821 / 275 | 4032 / 64 | 7853 | 57344 | 1 |

La [sonda 16](../Metal/SONDA-16.md) retira la ruta de segunda generacion,
adelanta el borrado y comprueba cada bit de presencia al retirar.

La [sonda 15](../Metal/SONDA-15.md) cambia reset y recuperacion por
inventario antes y despues del cierre. Ahorra 45 B RX frente a usb12.
No se ha medido la coexistencia de las tres funciones en el mismo ELF.

Los datos incluyen 13 paginas comunes y las DTE indicadas. La reserva
de [usb13](../Metal/SONDA-13.md) agrega exactamente 35 paginas respecto
a usb12. El codigo conserva el mismo tamano. La reserva no concede DMA.
En el [Ryzen](../Metal/SONDA-14.md) se observaron ocho segmentos soportados,
uno seleccionado y traduccion apagada. El coste del modelo de ocho segmentos
no acredita que se pueda activar en placa.

## Primera ampliacion a estudiar

Para un **perfil experimental nuevo de 0.2** estudiar hasta una pagina RX
auxiliar adicional. Esta propuesta sigue en diseno. Ningun perfil recibe
bytes adicionales por este documento.

| Partida | Criterio para decidir |
|---|---|
| Critico | Conservar una pagina de 4096 B. Si desborda, revisar el reparto y las operaciones privilegiadas por separado. |
| Auxiliar | Si la medida supera 4096 B, estudiar una segunda pagina. Fijar el limite de bytes utiles segun el ELF aprobado. |
| RX total | Hasta 12288 B de capacidad mapeada en ese estudio. Registrar los bytes de codigo por separado. El espacio sin usar no da permiso para agregar funciones. |
| Datos | Cobrar paginas completas por objeto, propietario y vida util. Documentar el coste de tablas y estado por separado. |
| Entrada y modulos | Conservar 512 y 2048 B respectivamente. Mantener drivers, UI y politica de aplicaciones en Ring 3. |

### Limite comprobado en el anfitrion

La [prueba de enlace](../../SQGrafo/check_link.py) reconstruye usb13,
coteja su SHA-256 y agrega relleno temporal a una sola carga por ensayo.
Verifica el tamano de la carga admitida y el motivo de cada rechazo.

| Carga | Llega a 4096 B y enlaza | Llega a 4097 B y se rechaza |
|---|---:|---:|
| Critica | +2 B | +3 B |
| Auxiliar | +19 B | +20 B |

Con 20 B mas en el auxiliar, el total seria 8191 B. El rechazo demuestra
por que hay que medir las cargas por separado. Una funcion real de ese
tamano costaria 20 B de codigo y, si se conserva el reparto y se amplia
el mapeo, una pagina RX adicional. Hay que volver a medir el ELF completo.
La pagina auxiliar adicional tampoco resuelve el exceso critico.
Las variantes temporales se descartan sin arrancar. El relleno prueba el
limite del enlace y no justifica por si mismo un aumento.

## Primera decision de la 0.2

El consumidor es el driver xHCI de Ring 3 y su lector. Deben poder perder
el acceso sin reutilizar el dominio mientras falte la confirmacion de una
CPU. La [sonda 12](../Metal/SONDA-12.md) comprueba la primera retirada en
Q35. La [sonda 10](../Metal/SONDA-10.md) confirma doce bajas de ECAM con
dos tareas de diagnostico en placa. Son imagenes distintas.

1. Medir en un perfil de laboratorio el coste de cotejar las doce
   identidades y la retirada con el inventario de la rama B. Conservar la
   denegacion del grupo y usar la misma imagen para la medida y los casos.
2. Comparar el reparto con la referencia elegida. Revisar duplicaciones,
   trabajo trasladable a Ring 3 y coste del nuevo mapeo. Conservar las
   comprobaciones de identidad, permisos y retirada.
3. Si no cabe, presentar la ficha siguiente antes de cambiar un contrato.
   Si cabe, conservar los topes. Un acuse caduco, una identidad repetida
   o una rama compartida sin exclusividad deben impedir la entrega.

### Ficha para decidir una excepcion

| Campo | Evidencia que debe quedar registrada |
|---|---|
| Necesidad | Perfil, servicio, operacion, fallo evitado y alternativa evaluada. |
| Coste | ELF de referencia y experimental con SHA-256. Antes, despues y diferencia por carga, modulo, paginas reservadas y datos. |
| Alcance | Limite exacto por partida, motivo, propietario y condicion para retirar la excepcion. |
| Pruebas | Caso util, fallo de la operacion y rechazo de un byte o pagina de mas. Otro perfil debe conservar sus limites. |
| Decision | Pendiente, aprobada o descartada por el propietario. Vincular la decision al perfil y la evidencia. |

Para aplicar una aprobacion, actualizar juntos el manifiesto, el enlace,
los mapas y el verificador del perfil. Verificar los bytes enlazados,
permisos, escrituras, dependencias, sitios especiales y destinos. Repetir
los casos afectados. Un aumento de cuota no cambia el estado de evidencia
ni retira ninguno de los [seis bloqueos](CIERRE-V1.md).

## Reproduccion

Desde la raiz, el plan coteja registros. Los seis comandos finales
reconstruyen y contrastan las imagenes con los informes guardados.

```powershell
python -B SQGrafo/plan.py
python -B -m unittest discover -s SQGrafo
python -B -m SQGrafo.check_link
python -B -m tools closure
python -B -m tools parked_bench --review
python -B -m tools usb12 --review
python -B -m tools usb13 --review
python -B -m tools usb15 --review
python -B -m tools usb16 --review
```

Estos controles cuestan 0 B en Ring 0. Para acreditar ejecuciones nuevas
hacen falta los bancos QEMU o la prueba de placa del perfil correspondiente.
