# Cabina: grabadora y tablero separados

El tablero de Cabina vive en Rust no_std y observa solo datos que su
proveedor tiene autoridad para entregar. La vista previa Q35 cuenta
cambios de panel, espacio y puntero y avisos de inicio de sesion USB.
No conserva teclas ni muestra audio, GPU o estado general de Ring 0.

## Frontera de Ring 0

No se agrega una puerta ni una tabla al kernel en este corte. Si un
banco identifica un hecho privilegiado que Ring 3 hoy no puede ver,
probar un productor minimo en un perfil separado antes de integrarlo.

- Ring 0 anota el hecho en el origen: secuencia, reloj/unidad, tipo,
  objeto acotado, generacion y motivo enumerado. Sin punteros ni datos
  del usuario. Anillos acotados por CPU cuando haya mas de un emisor.
- Publicar primero el cuerpo, luego la secuencia confirmada. No
  bloquear ni esperar al visor. Contar saltos, sobrescrituras y
  descartes por reentrada; una vista sin fuente no equivale a cero.
- Exponer solo una copia o prestamo R/NX revocable al servicio de
  Cabina. Ring 3 filtra y correlaciona; no modifica registros, no
  recibe un mapa arbitrario y no adquiere autoridad de control.
- No prometer persistencia tras reinicio ni orden global entre CPUs
  antes de probarlos. Distinguir una razon observada de una deduccion.

## Reproducir la vista previa

```powershell
python -B -m tools cabina_bench
python -B -m tools cabina_bench --show
```

F2 abre Cabina, mover el puntero actualiza el contador y Esc vuelve.
El banco comprueba F2, puntero y Esc en el mismo arranque. El movimiento
probado copia 40 filas en vez de 600; el compositor vuelve a WAIT.
Esta variante conserva el ELF del escritorio normal y reutiliza el
supervisor Q35 con el limite RX ajustado al cliente de prueba. El visor para informes de
audio sigue siendo `cabina_audio`; aun no alimenta este panel en vivo.
