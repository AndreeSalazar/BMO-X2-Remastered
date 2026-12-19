# Sonda Ryzen: MASTER 5 / 10 / 11

Perfil experimental separado. No instala, no cambia UEFI, no arranca
aplicaciones ni cierra Ring 0. Es un paso entre la [topologia](../CPU/RYZEN-METAL.md)
y una medicion real. La Sonda 05 permanece independiente.

```powershell
python -B -m tools master_timing
python -B -m tools master_timing --prepare
```

El primer comando ensambla dos veces y verifica el ELF, luego arranca
QEMU dos veces con 12 vCPU. Comprueba cada suma por LAPIC, el orden
de las rondas, los sellos TSC, el p50/p99 de la pantalla y el HLT
final. Los controles sin SMT y con suma alterada no deben dar FIN.
En QEMU se rotula SOLO CORRECCION: no comparar sus tiempos con metal.

El segundo solo fabrica `esp/` y un `manifest.json` al lado, dentro
de `build/host/master-timing-*`. El manifiesto identifica el ELF, el
cargador y la configuracion. Para una prueba fisica se usa un medio
aparte y el menu de arranque puntual. No usar la particion donde
vive la Sonda 05. No se modifica ninguna particion automaticamente.

## Lectura de pantalla (hex)

| Fila | Dato |
|---|---|
| BSP / ALTA | LAPIC del coordinador y mascara de los doce que respondieron |
| CPU / FUENTE | Firma del procesador; 0 es CPUID AMD nativo; 000B0000 es el origen QEMU |
| SMT / MUESTR | Hermano del BSP admitido (LAPIC 1) y muestras por modo (006C) |
| 5, 10, 11 P50 / P99 | Ticks del TSC del BSP entre inicio de despacho y fin de recoleccion/validacion |
| ESP 5, 10, 11 | Percentiles desde fin de publicar hasta fin de recoleccion/validacion; no son tiempo puro de espera |
| BLOQ / SUMA | 110 bloques y suma 396478720 por ronda |

Cada modo ejecuta la misma suma de 110 bloques de 256 enteros. Son
las seis permutaciones de 5/10/11, repetidas 18 veces: 324 rondas y
108 muestras por modo. Solo se usa el reloj del BSP. El perfil real
exige RDTSCP y TSC invariante; no calibra segundos ni frecuencia
efectiva y no toma tiempos de otros hilos.

El perfil acepta BSP 0, la firma 00A20F12 y seis pares SMT verificados.
La reserva durante rondas usa PAUSE, no HLT. El panel dice RESERVA
ACTIVA; HLT se verifica al final. El ensayo mide una carga sintetica
en un estado de reposo definido, no representa consumo o latencia
con audio/teclado. La siguiente comparacion es agregar un perfil de
reposo real con despertar comprobado y una carga representativa, sin
mezclar resultados de ambos perfiles.

Registro [QEMU](../../Reports/amd-master-timing.json): ELF 10176 B,
RX 2121 B y 56 KiB de datos. El registro y su espacio de
ordenamiento reutilizan el pie de la pila de arranque; no reservan
paginas adicionales. La huella coincide con el paquete preparado.
