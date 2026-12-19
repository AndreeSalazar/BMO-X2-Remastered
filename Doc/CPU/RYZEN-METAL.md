# Ryzen 5 5600X: mapa de trabajo para la próxima prueba en metal

Relectura del 2026-12-19 desde Windows, sin reiniciar ni tocar la UEFI. No
es una ejecución de BMO. La [ficha de AMD](https://www.amd.com/es/products/processors/desktops/ryzen/5000-series/amd-ryzen-5-5600x.html)
describe Vermeer con 6 núcleos, 12 hilos y 32 MB de L3; la geometría de este
equipo se cotejó con CPUID por hilo y MADT.

## Lo observado en este equipo

- Firma `00A20F12h` (familia 19h, modelo 21h, stepping 2). Los pares
  SMT por CPUID son **0/1, 2/3, 4/5, 6/7, 8/9 y 10/11**. La MADT enumera
  primero pares y después impares: `0,2,4,6,8,10,1,3,5,7,9,11`. Ni el orden
  de la MADT ni un índice de Windows sirven como identidad del BSP.
- La hoja `8000001Dh` devolvió L1D de 32 KiB, L1I de 32 KiB y L2 de
  512 KiB por núcleo (compartidas entre los dos hermanos). L3 de 32 MiB
  con 12 hilos en el mismo grupo observado. No hay razón topológica para
  partir esta máquina en dos dominios de MASTER.
- Para volver a leer las cachés desde Windows, usar un proceso auxiliar:
  `pwsh -NoProfile -NonInteractive -File tools/amd/amd_threads.ps1 -Cache`.
  El comando solo cambia temporalmente la afinidad de ese proceso.

## Qué hay en la carpeta y qué falta

| Carpeta del perfil | Revisión | Próxima prueba |
|---|---|---|
| `bootstrap`, `identity`, `topology` | El directorio Limine y el perfil MASTER validan el LAPIC y la topología por CPU. TCG usa una ruta CPUID alternativa rotulada. MASTER es un ensayo estrecho: fija BSP 0 y stepping 2. | Capturar BSP, 12 LAPIC únicos y pares por CPUID en el propio arranque. No flexibilizar firma ni IDs para hacer pasar una prueba. |
| `smp`, `diagnostics` | MASTER ya reparte 110 bloques iguales con 5, 10 y 11 trabajadores. La rama de espera incluye una variante QEMU que duerme al hermano del MASTER. | Ensayo de tiempos con reposo observado, misma entrada y checksum en cada modo. No atribuir tiempos de TCG al Ryzen. |
| `local`, `ipi`, `services`, `pair` | Separan reloj, entrega, contextos, mapas y retirada. La [Sonda 05](../Metal/SONDA-05.md) aporta una foto física de reapertura sin DMA. | Demostrar en un solo ELF los acuses y la retirada coordinada antes de sumar dispositivos. |
| `contracts` | Fija sitios y límites por perfil. | Cada nueva medición se añade en otra sonda, sin reescribir las referencias del perfil aprobado. |

La Sonda 05 no integra Cabina F2 ni USB, GPU o audio. El primer objetivo de
Cabina física es un panel que lea un recibo nativo mínimo y distinga
**configurado**, **observado** y **NO MEDIDO**. No instalar el Q35 en metal.
El [cierre de Ring 0](../Arquitectura/CIERRE-V1.md) sigue pendiente: 12 CPU
en el mismo candidato, grupo USB B completo, RID/DTE, DMA con drenaje,
IRQ física diferenciada del reloj y repetición desde arranque frío.

## Orden recomendado: exprimir sin gastar hilos por costumbre

1. **Un MASTER y cinco trabajadores** como referencia: trabajo por lotes en
   núcleos distintos. Si BMO observa BSP 0, los trabajadores empiezan en
   LAPIC 2/4/6/8/10. Dejar el hermano 1 en reposo. El presupuesto de audio
   y entrada no se consume para aumentar el porcentaje de uso.
2. Comparar **5 → 10 → 11** con el mismo trabajo y las seis rotaciones de
   orden. 10 agrega SMT solo en los cinco núcleos de trabajo; 11 agrega el
   hermano de MASTER. Cotejar checksum por ejecutor y total, tiempo por lote,
   p50/p95/p99, espera del coordinador y plazos vencidos. Para comparar no
   valen 10 con espera activa y 11 con reposo distinto sin registrarlo.
3. Separar carga de cómputo y carga que desborda la L3 con bloques de salida
   disjuntos. Registrar latencia de despertar y trabajo/segundo. Conservar
   el reparto de más hilos solo si mejora trabajo útil sin empeorar p99 ni
   los plazos de entrada/audio. No inferir vatios, temperatura ni frecuencia
   efectiva de estos resultados ni cambiar PBO, BIOS o voltajes.

Hasta correr este ensayo no hay ganador SMT en metal. No ampliar la puerta
de Ring 0 para elegir el modo: el mecanismo sigue abajo y la política, cuando
haya medidas, se puede expresar en Ring 3.

El primer ELF de esta comparacion es la [sonda MASTER 5/10/11](../Metal/SONDA-MASTER.md).
