# Drivers de ORQUESTADOR

Ring 0 reserva presupuesto para mecanismos de autoridad compartidos.
El espacio de codigo, pilas, colas y buffers propios de cada driver
pertenece a su proceso de Ring 3 y se carga segun su perfil. El numero
de drivers aumenta el estado de los servicios, con cuotas por proceso
y por dispositivo. El codigo del nucleo solo cambia si falta un mecanismo
privilegiado reusable.

| Recurso | Mecanismo privilegiado | Responsabilidad de Ring 3 |
|---|---|---|
| Dispositivo | Concesion con identidad, propietario, derechos y generacion. | Enumeracion y seleccion de candidatos bajo una politica de servicio. |
| Registros MMIO | Mapear solo el rango concedido, con permisos y tipo de memoria definidos. Retirar el mapeo al revocar. | Protocolo, anchos de E/S, colas, estados y reintentos del dispositivo. |
| Interrupcion | Asociar la fuente a una capacidad de evento. Confirmar o enmascarar en el controlador de interrupciones segun contrato. | Esperar por `WAIT` y atender o reconocer el evento segun el dispositivo. |
| DMA | Aislar un dominio comprobado, fijar buffers y validar direccion, longitud y vida de la concesion. | Construir descriptores y hacer transferencias dentro del dominio. |
| Retirada | Desactivar la fuente, invalidar accesos y confirmar que el dispositivo ya no alcanza los buffers antes de reutilizarlos. | Terminar la sesion y liberar sus estructuras. |

Para DMA directo se requiere aislamiento comprobado con la granularidad
que ofrece el equipo. Si la maquina no puede aislar esa concesion, el
perfil directo se rechaza. Lo mismo vale para rangos de E/S mas amplios
que el permiso del driver. El nucleo mantiene la autoridad aunque el
driver termine sin cooperar.

El ABI sigue teniendo dos puertas, `WAIT = 0` e `INVOKE = 1`. Recursos
y derechos se expresan como capacidades. Audio, video, GPU y otros
protocolos usan servicios de Ring 3 y agregan perfiles sin reservar
codigo especial en Ring 0. El HOST registra los recursos solicitados,
el presupuesto y las dependencias del servicio antes de cargarlo.

Para introducir un mecanismo nuevo hay que mostrar que un primer servicio
lo necesita, medir cuantos bytes y reservas agrega, y probar concesion,
denegacion y retirada. Empezar con una fuente emulada, un driver CPL3 y
otro contexto sin derechos. GPU o audio fisicos llegan cuando sus recursos
tengan ese contrato. Este plan esta en diseno.

La [frontera de drivers del BMO-X2 original](../../BMO-X2/contracts/DRIVER-SERVICES.md)
es la referencia para capacidades, revocacion y entrega de eventos.
