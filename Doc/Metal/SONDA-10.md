# Sonda 10. Servicios de diagnostico activos

El servicio de entrada necesita la retirada durante actividad en CPL3.
Dos tareas de un dominio de diagnostico revisan el grupo indivisible y
la identidad xHCI sin permisos. Exigir ambas antes de retirar y despues
de retirar, junto a los doce acuses. Sin derechos, reset, DMA ni reciclaje.
Limites de 4096 B criticos, 8192 B de codigo y 57344 B de datos.
Rechazar contexto falso, hoja presente, tarea ausente o acuse viejo.

## Resultado en metal

[Foto](../../Reports/metal-839d0ab.png) y [registro](../../Reports/metal-839d0ab.json)
del arranque 839d0ab. Los nueve archivos del menu coinciden tras el
arranque. CPL3 6/6, doce bajas, cero errores y grupo 11B con BME 108.
El puente y xHCI conservaban el permiso de iniciar transferencias.
El panel no demuestra actividad DMA ni una entrega exclusiva.

Para 0.2 probar en el candidato integrado la retirada con el servicio
de entrada real y los doce hilos. Empezar en Q35 y exigir rechazo
sin reutilizacion si falta un acuse. Mantener cerrada la ruta fisica
hasta demostrar aislamiento o entrega exclusiva de los cinco miembros.

## Arranque manual

En el menu BMO seleccionar la opcion 7, USB B 10, servicios CPL3.
Guardar la foto completa con el titulo, las parejas y el final. La
pantalla se detiene a proposito. Comparar estos campos en hexadecimal.

| Campo | Primero | Segundo |
| --- | --- | --- |
| FASE HOJA | 00000009 | 8000001E |
| CPL3 EN FIN | 00000006 | 00000006 |
| MP LISTOS | 00000FFF | 00000FFF |
| FASE ACUSE | 00000001 | 0000000C |
| BAJA ERROR | 00000FFF | 00000000 |
| GRUPO BME | 0000011B | registrar la mascara |
| RID MODELO | 00002B03 | 149C1022 |
| VISTOS COD | 00000101 | 00000000 |

Exigir `USB B DENEGADO / SIN DMA` y `FIN / 2 CPL3 / 12 BAJAS / BLOQ`.
La mascara 6 identifica los AP 1 y 2. Solo interpretar la fila CPL3
tras preparar el mapa, pues reutiliza dos campos de topologia.
Un 108 en BME indicaria que el puente y xHCI conservan el permiso de
iniciar transferencias. Incluso con BME cero se mantiene la denegacion.
En fase 8, COD 70, 71 o 72 senala rechazo de plataforma, puente o grupo.
ERROR 50 indica fallo de validacion y 60 tiempo agotado. Conservar la
foto si falta cualquier acuse. No dar por cerrado el candidato integrado.

## Medida

Dos tareas del mismo dominio de diagnostico se ejecutan en paralelo con
el supervisor. El AP 1 coteja los cinco miembros y filtra BME. El AP 2
compara el modelo xHCI. Ambos reciben datos por registros y publican
resultados en un buzon comun. El BSP exige ambas respuestas y doce
lecturas de supervisor antes del XCHG. Despues avisa a las tareas. La
puerta 31 coteja el marco CPL3 en IST4, el turno, la hoja ausente y un
retorno por puesto. Cada AP vuelve al supervisor para recargar CR3 y
probar la baja con el fallo de pagina esperado. El resultado global
exige doce puestos confirmados y ambos retornos. Sin vuelta a usuario.

El codigo RX de usuario es fijo, sin pila ni llamadas a drivers. Solo
tiene accesibles su texto y el buzon RW/NX. Este reutiliza el marco 8
de prueba de RAM desde el inicio. Las dos vistas del buzon apuntan al
mismo marco con permisos distintos. La hoja ECAM de supervisor es
independiente. Las dos tareas comparten confianza, sin aislamiento
mutuo ni derechos de dispositivo. La ventana de inventario se cierra
antes de publicar ECAM. El panel usa el mapa restaurado del cargador.

El [contrato](../../tools/amd/active_contract.py) mide 3531 B de codigo
principal y 65 B de usuario, ambos incluidos en los 3596 B criticos.
Los 922 B auxiliares de inventario ACPI y pantalla solo se ejecutan
en el mapa del cargador. Total 4518 B de codigo, 537 B mas que la 09.
Tres paginas RX por alineacion y separacion de permisos, dos mas que
en la 09. Datos RW sin cambio, 49152 B. El presupuesto permanece igual.

## Evidencia y limites

[Banco](../../Reports/ryzen-active.json), [captura Q35](../../Reports/ryzen-active.png)
y [menu](../../Reports/ryzen-active-menu.json). El ELF de placa rechaza Q35.
El positivo solo adapta la tabla de placa. La traza exige entrada CPL3
en ambos AP antes de la retirada y retorno de ambos tras ella. Se cotejan
los cuatro segmentos del ELF, tablas finales, marcos y ausencia de
escrituras de configuracion PCI despues de la entrada.

El [modelo de entrega](../../tools/amd/group_reservation.py) exige los
cinco miembros de una misma sesion y generacion, sin propietario, con
interrupciones cerradas, Command sin BME ni decodificacion, drenaje y
acuses completos. Los recibos positivos son sinteticos. La 10 carece
de prueba de entrega fisica. Faltan aislamiento o propiedad exclusiva
y repetir la retirada con el servicio USB real en el candidato integrado.
No ejecutar FENCE ni modificar PCI en la placa.

    python -B -m tools active_bench --review
    python -B -m tools active_bench
    python -B -m tools retire_menu --active
    python -B -m tools retire_menu --active --media A:/

Cotejar los nueve archivos del menu tras el arranque. Para recuperar
las seis opciones restaurar solo el limine.conf respaldado en EFI/BMO-X2
y comprobar con `python -B -m tools retire_menu --revoke --media A:/`.
El ELF 10 quedara fuera del selector.
