# Actualizaciones de BMO-X2_R

[Volver a Sistema](../Sistema/README.md) | [Criterios de cierre](../Doc/Arquitectura/CIERRE-V1.md)

## Avance #014 / 0.2.9: Rust CPL3 y doce bajas

[Sonda 20](../Doc/Metal/SONDA-20.md): nueve casos QEMU, dos AP ejecutan
Rust antes de la retirada ECAM. Control de fuente de seguridad y
FLR sin autoridad de dispositivo. Candidato instalado como opcion 12 en A: con respaldo y cotejo de 15
huellas; pendiente de arranque fisico. CORE sin cambio.

## Avance #013 / 0.2.8: propiedad indivisible en Ring 3

[Politica Rust](../Doc/Arquitectura/GRUPO-PCI-02.md): seis tests, dos
arranques QEMU y contraste de la rama real. Detecta funcion de seguridad,
FLR inseguro y falta de recibos. No entrega propiedades fisicas.
Cero bytes nuevos en CORE. Los dos requisitos integrados de 0.2 siguen.

## Avance #012 / 0.3.4: reserva externa observada en metal

La [foto original de SONDA 19](../Reports/metal-c47a325.jpg) y la
[identidad del medio tras el arranque](../Reports/metal-c47a325.json)
acreditan 2 MiB externos, 65536 DTE y cero concesiones. El avance
integrado sigue HOST; no se programo DMA. Faltan aislamiento y drenaje.

## Avance #011 / 0.3.3: reserva externa aprobada

Nueve arranques QEMU y la copia del menu validan la arena DTE 2 MiB
sin publicarla. La foto de SONDA 18 mostro fase 09 y RTE enmascaradas;
la transcripcion queda como observacion, pendiente de fijar el original.
CORE conserva su huella; opcion 11 instalada en A: con respaldo comprobado.
Falta la foto del arranque fisico.
[Detalles](../Doc/Metal/SONDA-19.md).

## Avances #009 y #010 de BMO-X2_R

0.2.7 comprueba cuatro fallos CPU+PCI simultaneos en Q35 con el mismo
ELF usb16; se rechazan 32 controles. 0.3.2 comprueba la arena DTE
completa de 2 MiB en HOST y 54 controles de reserva y recibo.
No se amplia Ring 0 ni se concede DMA. Las dos etapas siguen
pendientes de metal. Ver [aislamiento](../Doc/Arquitectura/AISLAMIENTO-02-03.md)
y [arena](../Doc/Arquitectura/ARENA-DTE-03.md).

## Avance #008 de BMO-X2_R

El avance 0.2.6 prueba la [retirada por parejas SMT](../Doc/Arquitectura/AISLAMIENTO-02-03.md)
en Q35. En las [15 capturas](../Reports/smt02.json) se conserva el
lector y el driver de usb16. Un cierre normal y catorce abortos terminan
sin permisos. El cotejo de GP13 distingue el enlace PIC LNKH del
candidato APIC 39. Sigue pendiente la foto de la opcion 10.

## Avance #007 de BMO-X2_R

La [foto 17](../Reports/metal-86baba7.png) acredita en METAL doce
retiradas de una pagina privada sin error y USB B denegado. El xHCI
anuncia INTC. El paquete AR14 apunta a GSI 39. El avance 0.2.5 queda
en QEMU con la [sonda 18](../Doc/Metal/SONDA-18.md) y su opcion manual
10 en la FAT32. Falta la foto 18. No se habilita DMA fisico.

## Avance #006 de BMO-X2_R

La [sonda 17](../Doc/Metal/SONDA-17.md) mide el pin y la linea INTx
del puente y del xHCI, BME, ACS y pendientes tras los doce acuses.
Los [28 casos](../Reports/ryzen-route.json) y la [opcion manual 9](../Reports/ryzen-route-menu.json)
se probaron en Q35. La foto de placa se registro en #007.

## Avance #005 de BMO-X2_R

La 0.2.3 contrasta en el mismo arranque Q35 los doce acuses, la tabla
MADT, las lineas INTx y las condiciones de los cinco miembros de USB B.
El [banco de rutas](../Reports/route02.json) conserva el ELF usb16.
El cotejo del Ryzen y la EFI es de solo lectura. Se conserva la sonda 14.
[Limites y reproduccion](../Doc/Arquitectura/AISLAMIENTO-02-03.md).

## Avance #004 de BMO-X2_R

En la 0.2.2 se rechazan [25 fallos de identidad y acuse](../Reports/cpu02.json)
en QEMU. El [cotejo de las doce CPU](../Reports/phase02.json) distingue la
posicion MADT de la identidad APIC. Se conservan los bloqueos de placa.
SUPER GRAFO sigue por separado [los grupos de la 0.2 y la 0.3](../SQGrafo/README.md).

## Avances #002 y #003 de BMO-X2_R

El [registro por etapas](../Doc/Arquitectura/AVANCES.md) parte de #001
en 0.1 QEMU. La 0.2.1 detecta cambios en los cinco miembros de USB B
virtual. La 0.3.1 mide en HOST el coste de cubrir los RID. Se conservan
las cuotas, el lector y el bloqueo de DMA fisico.
[Pruebas y limites](../Doc/Arquitectura/AISLAMIENTO-02-03.md).

## Retirada ante fallos de CPU y USB B

La [sonda 16](../Doc/Metal/SONDA-16.md) borra la autoridad del canal
antes de esperar a los once AP. Diez arranques del mismo ELF en Q35
incluyen una baja normal, perdida de un acuse, acuse previo y dos cambios
de PCI entre lecturas. [Resultados](../Reports/usb16.json).
El [informe de la 0.2](../Reports/phase02.json) separa los dos bloqueos
en placa. La version registrada sigue en 0.1.

## Retirada e inventario de USB B

La [sonda 15](../Doc/Metal/SONDA-15.md) reunio los doce acuses y dos
barridos del grupo de cinco miembros en un arranque Q35. Solo el xHCI
directo recibio DMA virtual. B sigue bloqueada. El lector conserva sus
bytes y la imagen cabe en las cuotas base. Ver el [informe](../Reports/usb15.json).

## Proteccion del CORE en HOST y QEMU

El [candado de compilacion](../Doc/Arquitectura/CORE.md) protege ocho
imagenes base. El [banco de usb13](../Reports/core-guard.json) cotejo
cinco arranques en Q35 y 31 controles negativos en HOST. Las dos cargas
de codigo conservaron sus bytes y permisos en las dos muestras. Siguen
pendientes el aislamiento de USB B y la integracion fisica.

El [ensayo con el lector original](../Reports/core-retire.json) obtuvo
doce acuses de retirada, una reapertura y una baja final local en un
solo arranque Q35. El lector y el CORE conservaron sus huellas. Ver
[el recorrido y sus limites](../Doc/Arquitectura/CORE.md).

## Recibido en METAL

- [SONDA 09](../Doc/Metal/SONDA-09.md). Retirada del acceso de CPU a ECAM en los 12 hilos.
- [SONDA 10](../Doc/Metal/SONDA-10.md). Dos tareas de diagnostico CPL3 durante la retirada.
- [SONDA 14](../Doc/Metal/SONDA-14.md). La [captura fisica](../Reports/metal-0e8dd33.png)
  y el [registro](../Reports/metal-0e8dd33.json) corresponden a la opcion 8.
  AMD-Vi anuncia ocho segmentos y selecciona uno. Traduccion apagada.
  USB B permanece bloqueado. No se concedio DMA.

## Pendiente para 0.2

El [coste de la integracion](../Doc/Arquitectura/PRESUPUESTO-02.md)
se midio en laboratorio con una sola retirada. Mantener las cuotas actuales.

1. Verificar identidades, ejecutores y retirada de las doce CPU en la
   misma imagen del Ryzen que justifique el control del grupo.
2. Contrastar alias y rutas de la [rama B](../Doc/Metal/USB-B.md) del Ryzen.
   Resolver el bus maestro heredado y acreditar aislamiento o control
   exclusivo del grupo completo. Mientras falte evidencia, mantener el bloqueo.

## Despues de 0.2

- 0.3. Cubrir los RID con tablas DTE, limitar el DMA al buffer concedido y
  comprobar la retirada antes de reutilizar memoria.
- 0.4. Probar entrega, retirada y reanudacion de interrupciones.
- 1.0. Repetir en frio con la misma imagen en el Ryzen. Verificar teclado,
  raton, desconexion, reinicio y rechazo de permisos antiguos.

## Integraciones para uso diario

| Entrega | Prueba que falta en el mismo sistema |
| --- | --- |
| Escritorio y terminal | Abrir la terminal, ejecutar un comando y devolver el foco al editor. |
| Entrada y audio | Usar teclado, raton y salida de sonido fisicos desde los servicios. |
| Aplicaciones | Lanzar DOOM desde el escritorio y regresar sin reiniciar. |
| Archivos | Guardar en un medio de prueba, reiniciar y recuperar el contenido. |

Estas integraciones se siguen por separado del cierre de Ring 0.
La [guia de mantenimiento](../Doc/Mantenimiento/MADURACION.md) indica
que artefactos conservar. Los informes y las fuentes mantienen sus rutas.
