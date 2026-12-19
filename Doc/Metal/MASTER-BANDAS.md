# MASTER: primer par en Ryzen y banco grafico

## Primer par en el Ryzen 5 5600X

Dos fotos del propietario, 19 de diciembre de 2026. Una ejecucion por modo,
con las imagenes del menu de 6f5c66d. Ambas muestran CPUID 00A20F12, fuente
0, BSP 0, alta FFF (12 hilos), SMT 1 y 108 muestras por ancho. Cada ronda
procesa 110 bloques; la suma de ambos perfiles es 17A1C900. Ambos llegan a FIN.

| Trabajadores | PAUSE p50 / p99 | REPOSO p50 / p99 |
|---|---:|---:|
| 5 | 11248 / 11840 | 24494 / 24827 |
| 10 | 6993 / 7474 | 15244 / 15799 |
| 11 | 6475 / 7141 | 13875 / 14356 |

Valores en ticks TSC, no en tiempo de cuadro. REPOSO contabilizo 2142
entradas al camino nativo, mascara FFE, PAUSE/MOD 0/0. El p99 de REPOSO fue
entre 2,01 y 2,11 veces el de PAUSE en este par. No mide potencia, permanencia
electrica en reposo ni coste aislado de despertar. No fija una politica ni
prueba IRQ, USB, audio, DMA o FPS. Preservar las imagenes. Se necesitan dos
pares adicionales con el orden alternado antes de cerrar la comparacion.

## Banco de composicion por bandas

Desde la raiz:

    python -B -m tools doom_host --memory-wad
    python -B -m tools frame_bands

Reutiliza el cuadro real del reproductor de Freedoom y el oraculo RGB de
doom_color. El escalado de 640x400 a 800x600 usa un origen inmutable y
bandas completas de salida sin solapamiento. Rust entrega a cada trabajador
solo su porcion mutable. Si la entrada o la banda no es valida, no escribe.
La ruta anterior del invitado escala en el mismo buffer; no se paraleliza
ese camino ni se modifica el binario de arranque para esta prueba.

El banco ejecuta 1, 5, 10 y 11 en dos ordenes opuestos. Cada caso tiene
16 calentamientos y 108 muestras. El modo 1 se ejecuta en el coordinador
sin barreras; los demas incluyen el despacho y la espera, con hilos ya
creados. Compara los 480000 pixeles de cada salida y comprueba que el
oraculo rechaza una alteracion. El informe y las salidas quedan en
build/host/frame-bands-*. Los buffers completos del banco requieren unos
2,81 MiB en conjunto para el origen y el destino, aparte del oraculo.

Estos tiempos son del anfitrion Windows, sin afinidad fijada y bajo su
planificador, no mediciones del MASTER de BMO, ni de QEMU ni de FPS. El motor
no esta en el tramo medido. Siguiente criterio: en BMO, comprobar los
mismos pixeles y medir p99 de composicion bajo juego e input antes de elegir
5/10/11. El paso de banda pertenece a Ring 3, no al supervisor.

Primera ejecucion en Windows sobre el 5600X (us, p50 / p99; valores
redondeados). Todos los modos produjeron los mismos 480000 pixeles.

| Trabajadores | Orden ascendente | Orden descendente |
|---|---:|---:|
| 1 | 226 / 342 | 228 / 285 |
| 5 | 108 / 252 | 77 / 199 |
| 10 | 136 / 231 | 137 / 208 |
| 11 | 148 / 194 | 146 / 209 |

Cinco tuvo la menor mediana paralela en ambas pasadas, pero no el menor
p99 en ambas. No asumir que mas hilos mejoran la respuesta de BMO.


## Bandas en el invitado Q35

    python -B -m tools doom_color --bands

Arranca el cliente de color original y cuatro variantes CPL3 (1/5/10/11
bandas), con un solo vCPU. Reutiliza el escalado por fila; cada exposicion
activa prepara una banda en el bufer privado. Las bandas van de abajo
arriba para no pisar la semilla, y solo la primera fila de pantalla
necesita escalado inverso dentro de la misma fila. Se conserva la
retrocompatibilidad de la variante original y el supervisor de display
permanece byte por byte. El perfil no ejecuta el motor invitado.

Cada ancho termina con 1014 turnos y produce los 480000 pixeles del
oraculo RGB. La semilla invalida se rechaza en el turno 950; no publica
pixeles. El [recibo](../../Reports/doom-color-bands.json) separa las
huellas del ELF, del cliente y de la salida. No mide escalado del CPU.

Para el siguiente perfil SMP el origen se debe separar del destino:
conceder solo lectura del origen y salida exclusiva por banda, reunir
recibos de la misma generacion y no publicar ante falta, duplicado o
vencimiento. Medir primero un lote real y mantener el camino sin SMP
para lotes chicos. Despues comparar 1/5/10/11 en el mismo perfil con
entrada activa, y en metal antes de fijar una politica para el Ryzen.
