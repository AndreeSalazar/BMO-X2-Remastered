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

## Dos trabajadores CPL3: primer lote SMP en Q35

    python -B -m tools frame_bands_smp

El perfil experimental parte de la pareja Ryzen verificada. Arranca dos
clientes en APIC 2 y 4, con raices distintas y sin cambiar los archivos
NASM del perfil normal. Se arman overlays dentro de build. El origen de
las dos filas, extraidas del cuadro Freedoom, es comun R/NX. Cada cliente
escribe un borrador exclusivo de 800 pixeles; el coordinador puede leer
el segundo borrador, pero solo usa ese permiso tras el recibo vigente.
Solo el coordinador puede escribir el frente de prueba. En la baja,
el overlay retira las hojas extra junto con las otras concesiones.

QMP inspecciona ambas tablas de paginas, conserva el origen y confirma
los 1600 pixeles de ambos borradores contra el oraculo. Se ejecutan tres
arranques independientes: recibo vigente, recibo obsoleto y recibo que
no llega al plazo. En los dos negativos ambos borradores son correctos,
pero el frente anterior sigue integro. El frente es RAM, no VGA ni una
publicacion atomica a un monitor. Los resultados estan en
[el recibo](../../Reports/amd-frame-bands-smp.json).

Este ensayo demuestra dos dominios que realizan trabajo en el mismo
arranque, no escalado 1/5/10/11, ni una mejora de FPS. No hay motor en
vivo ni cambios en PAUSE/REPOSO instalado. Lo siguiente es ampliar el
prestamo a un cuadro completo y mantener el control de recibos y plazos
antes de medir latencia de composicion y entrada en el Ryzen real.

## Regla de reparto: solo si falta

Un lote comienza con un participante y una banda reclamada. Si quedan
bandas por reclamar y todos los participantes del lote ya tienen una
banda asignada, MASTER puede admitir ayuda de otro nucleo fisico libre.
Si uno de los admitidos vuelve a estar libre, reutilizarlo va primero.
No se mueve una banda ya asignada, no se duplica y no se usa un umbral de
porcentaje CPU. Como maximo tres participantes distintos por lote;
el limite no es del sistema ni implica que todos los lotes usen tres.
La disponibilidad se aporta desde fuera: la regla no quita nucleos al
teclado o al audio y aun no resuelve su planificacion global.

[La cola](../../ring3/services/band_share.rs) conserva identidad por
nucleo, banda y generacion. El frente no cambia hasta completar todos
los recibos del lote. Cinco pruebas de host cubren los limites de cero,
uno y dos apoyos, participantes ocupados o reutilizables y recibos
invalidos. [El banco Q35](../../Reports/amd-frame-bands-share.json) usa dos
clientes: uno anuncia que esta listo y solo recibe la banda restante;
con acuse viejo o ausente el frente anterior sigue intacto. El limite
de tres se prueba en host; aun no corren tres clientes graficos en BMO.

## Cuadro completo: dos mitades y un descriptor (Q35)

    python -B -m tools frame_bands_smp --full

Con la misma regla de reparto, los APIC virtuales 2 y 4 escalan dos
mitades de 300 filas. El origen se comparte en solo lectura y cada
cliente solo puede escribir su mitad. Las hojas existentes bastan: no
se agregan tablas ni una puerta del supervisor. Los datos del ensayo
ocupan 1190 paginas (4,65 MiB), no contabilizadas como Ring 0. QEMU usa
256 MiB de RAM asignada; Limine no cargo este ELF en la VM de 128 MiB.

Al completar el par, el coordinador publica un descriptor que selecciona
las dos mitades sin copiarlas otra vez. Si vence el plazo o llega un
recibo viejo, el descriptor conserva el frente anterior, que el banco
mantiene en RAM como testigo. QMP comprueba ambas tablas, el origen
intacto, el relleno no escrito y los 480000 pixeles contra el oraculo.
Esto no conecta un lector, no presta una superficie al monitor y no
acredita un page flip. Ver [recibo Q35](../../Reports/amd-frame-bands-full.json).

Siguiente: tercer trabajador cuando falte trabajo y comparar 1/2/3 en
el mismo perfil, adaptador del compositor vivo con acuse de consumo y
medidas de latencia de entrada/audio y cuadro en el Ryzen fisico. No
modifica el arranque instalado ni la sonda fisica PAUSE/REPOSO.
