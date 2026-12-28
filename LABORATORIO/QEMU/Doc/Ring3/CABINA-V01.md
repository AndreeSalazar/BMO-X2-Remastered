# Cabina v0.1: contrato de evidencia

**Congelado el 2026-12-19.** Se congela el significado de los datos, no el
diseño del panel, el código del juego ni Ring 0. El corte separa tres hechos
que se confundían: fin de una voz, entrega PCM y sonido físico. Permite
seguir refinando el Ryzen sin cambiar cómo se leen las pruebas anteriores.

## Procedencia obligatoria

| Fuente | Qué puede afirmar | Qué no puede afirmar |
|---|---|---|
| Invitado actual QEMU | Identidad del evento, estado de voz y PCM publicado | Windows o el altavoz recibió PCM |
| Puente QMP + Windows | Bloques leídos, descartados y búferes devueltos por WinMM | Audio nativo de BMO, sonido físico |
| Recibo importado | Hechos de otro arranque, rotulado explícitamente | Estado actual de esta sesión |
| BMO en metal | Solo un hecho observado en ese arranque, ligado al perfil/ELF | Equiparar resultados Windows/QEMU con la placa |

Sin fuente o cobertura, mostrar **NO MEDIDO / SIN EVIDENCIA**, nunca cero
por defecto. No se infiere una pérdida por un hueco en el historial.
La prueba de metal no mueve este contrato ni lo da por validado antes
de arrancar el ELF correspondiente.

## Recibo de voz en Q35 y ruta PCM

Cinco enteros de 64 bits little-endian (40 bytes): ID por arranque, orden,
estado, primer y último bloque. Los bloques son ordinales desde 1.
Cero en un extremo significa que todavía no existe ese extremo. Una voz
terminada conserva su último bloque. No juntar IDs de arranques distintos.

| Estado | Significado |
|---:|---|
| 1 | Pedido registrado |
| 2 | Rust aceptó la voz |
| 3 | Voz con PCM publicado, todavía en mezcla |
| 4 | Mezcla de la voz completada |
| 5 | Pedido rechazado |
| 6 | Fin anticipado, motivo no registrado (recibos anteriores) |
| 7 | Doom llamó al adaptador para detener la voz |
| 8 | Una orden aceptada reutilizó el canal de una voz en curso |

7 y 8 son decisiones de la mezcla, neutrales para el transporte. Una orden
rechazada por Rust no cancela por sí misma la voz anterior. Ni terminar una
voz ni reutilizar un canal demuestra que el jugador oyó un corte. **Perdido**
se reserva a bloques concretos que el puente descartó deliberadamente.
**Pendiente** significa que no se procesó el tramo; **devuelto** significa
que WinMM devolvió el búfer sin que el cierre lo cancelara. No prueba sonido
físico. La ventana de dos voces y el historial del puente son acotados.

## Cómo evolucionar

Se pueden sumar fuentes, motivos y campos con versión explícita, pero no
reutilizar un código ni reinterpretar un informe antiguo. Un cambio
incompatible exige versión nueva y lector anterior conservado. El lector
de Ruta admite el recibo anterior (creado con versión de transporte 2) y
el actual (3). La versión de transporte no es la versión de este contrato.

No se congelan colores, navegación, tamaños de ventana, número de paneles ni
implementación. Los controles viven en `tools.doom.test_audio_route`. El banco
QEMU con WaveOut comprueba entrega, espera y descarte por separado.
