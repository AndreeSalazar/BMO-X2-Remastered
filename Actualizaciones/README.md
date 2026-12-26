# Actualizaciones de BMO-X2_R

[Volver a Sistema](../Sistema/README.md) | [Criterios de cierre](../Doc/Arquitectura/CIERRE-V1.md)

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

Empezar por [medir el coste de la integracion](../Doc/Arquitectura/PRESUPUESTO-02.md)
en laboratorio. Mantener las cuotas actuales hasta justificar y aprobar
una diferencia concreta por perfil.

1. Reunir los 12 hilos en la misma imagen, distinguir ejecutores y reposo,
   rechazar identidades repetidas y verificar la retirada por CPU. Las
   pruebas de las sondas 09 y 10 sirven de referencia para este paso.
2. Inventariar funciones, puentes, alias y rutas de la [rama B](../Doc/Metal/USB-B.md).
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
La [guia de mantenimiento](../Doc/Arquitectura/MADURACION.md) indica
que artefactos conservar. Los informes y las fuentes mantienen sus rutas.
