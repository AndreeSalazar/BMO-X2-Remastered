# MASTER y reparto de trabajo en Ring 3

La [SONDA 03](../Metal/SONDA-IPI.md) registro doce hilos y 88 acuses en el
Ryzen. Esta variante de [amd_pair](SMP-RUST.md) se ejecuta solo en
QEMU Q35 TCG. Comparte el limite autorizado y se enlaza por separado.

## Frontera de autoridad

1. El [BSP en NASM](../../kernel/cpu/amd/ryzen_5_5600x/pair/barrier.inc)
   exige doce altas y abre dos puestos. Los otros nueve AP participan
   en las barreras y esperan con HLT. El BSP conserva el control de
   los mapas, la retirada y la reapertura.
2. La [entrada](../../kernel/cpu/amd/ryzen_5_5600x/pair/context.inc) carga
   RDI con el canal y RSI con el cierre. Los dos escalares nuevos son
   RDX con la apertura del BSP y RCX con el LAPIC local. Solo informan.
   Los permisos siguen ligados al puesto y a la generacion. No hay una
   llamada privilegiada de MASTER ni un handle universal.
3. El [cliente Rust](../../ring3/services/master.rs) rechaza identificadores
   desconocidos. Cada instancia usa su pila privada y su propia raiz.
   Comparte la pagina de instrucciones RX. Los trabajos pasan por el
   mismo INVOKE y WAIT bloqueante del canal, sin compartir punteros.

| Apertura | Coordinador | Trabajador | Primer entero | Ultimo entero | Suma |
|---|---|---|---:|---:|---:|
| 2 | LAPIC 2 | LAPIC 4 | 131072 | 147199 | 2243977344 |
| 3 | LAPIC 4 | LAPIC 2 | 196608 | 212735 | 3300941952 |

En el primer intercambio el coordinador envia la primera base y el
trabajador contesta cero para indicar que esta listo. A partir de ahi
el trabajador devuelve la suma del lote anterior mientras recibe la
siguiente base. En el intercambio 64 recibe FIN (todos los bits a uno)
y entrega el ultimo resultado. Cada proceso usa 64 envios, 64 esperas,
64 lecturas y un cierre. Total de 193 entradas frente al limite de 256.

El trabajador exige la base exacta y suma 256 enteros consecutivos.
El coordinador coteja cada respuesta con `base * 256 + 32640`. Ambos
entregan el acumulado al cerrar. El bit 32 identifica al coordinador.
El banco recalcula el total en Python, verifica el bit y exige solape
dentro de cada sesion. Las dos sesiones deben quedar separadas por
los doce acuses y la limpieza. Si un extremo falla, el otro puede
haber terminado. El BSP exige ambos cierres correctos para aceptar.

## Coste medido

| Recurso | Bytes | Motivo |
|---|---:|---|
| RX critica NASM | 3939 | 3902 iniciales, 31 de reloj y 6 de entrega de escalares. Margen 157 |
| RX auxiliar NASM | 1410 | Canal y barreras. Total NASM 5349 |
| Datos de Ring 0 | 94208 | Doce puestos y once tablas |
| Rust | 606 | Una pagina RX y dos pilas privadas de 4096 B. Uso de pila comprobado hasta 80 B por instancia |
| Reserva total | 114688 | 28 paginas con las dos RX del nucleo. ELF de 18440 B |

En el primer ensayo se observo una parada PX tras retirar un servicio.
Un vector 48 pendiente podia llegar en el HLT de la barrera siguiente.
El [reloj](../../kernel/cpu/amd/ryzen_5_5600x/local/timer.inc) reconoce el
pulso prematuro solo si la recarga vale 1, el puesto esta inactivo y el
nuevo contador sigue vivo. Envia EOI y conserva turno, inicio y plazo.
El control retired_timer inyecta el vector local con IF cerrado en la
imagen de prueba. El resto de pulsos prematuros permanece bloqueado.

| Caso | Solape 1 en ms | Solape 2 en ms | CPU del proceso QEMU en s |
|---|---:|---:|---:|
| normal | 2.1144 | 1.1322 | 5.6875 |
| repeat | 2.6036 | 1.0079 | 5.1406 |
| retired_timer | 2.1433 | 0.9143 | 5.3906 |
| lost_both | 179.3689 | 180.4197 | 5.2969 |

El solape incluye suspensiones y se mide con HPET virtual. En lost_both
HPET cubre la perdida simultanea de la IPI y del reloj local. Los
segundos de CPU incluyen firmware y emulacion. Vatios, temperatura y
residencia fisica en reposo siguen sin medir.

## Semaforos y reproduccion

- Verde en QEMU para las dos sesiones con roles invertidos. El
  [informe](../../Reports/amd-dispatch.json) cubre 34 arranques. Incluye
  apertura y CPU invalidas, primer lote incorrecto, suma alterada,
  FIN falso, cancelacion, sello incorrecto y fallo de la segunda alta.
  El [verificador](../../tools/amd/pair_contract.py) comprueba el ELF,
  los [sitios](../../kernel/cpu/amd/ryzen_5_5600x/contracts/dispatch-sites.json)
  y los marcos. El banco altera 58 puntos y exige detectar cada cambio.
- Amarillo para trabajo sostenido, mas de dos aperturas y politica
  dinamica. QEMU avisa sobre SMT del modelo sintetico. Se cotejan los
  seis pares virtuales por QMP. Esta carga solo mide correccion.
- Rojo para copiar este ELF al Ryzen o activar DMA. Falta validar el
  reloj y el mapa de la placa en la ruta de servicios, y observar en
  metal las dos raices, los plazos y la revocacion.

Ejecutar desde la raiz. La segunda orden coteja el registro guardado.

```powershell
python -B -m tools pair_bench --dispatch
python -B -m tools pair_bench --dispatch --review
```
