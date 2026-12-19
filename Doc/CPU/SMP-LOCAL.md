# SMP local en el Ryzen 5 5600X simulado

Estado **qemu**. El [ensayo NASM](../../kernel/cpu/amd/ryzen_5_5600x/local)
prueba la base que necesita el futuro planificador de servicios Rust.
Se ejecutan dos tareas de confianza por procesador en CPL0. Comparten
raiz y privilegios. Los marcos siguen reservados al terminar.

## Entrada y entrega

1. Limine entrega doce descriptores y las bases del ejecutable. BSP 0
   contrasta firma, topologia, hipervisor, NX, PAT y xAPIC. Q35 TCG usa
   CPUID 0Bh. QEMU advierte sobre SMT en el modelo sintetico. El banco
   contrasta los seis pares con QMP y la identidad guardada por cada CPU.
2. El BSP construye las tablas, enmascara el PIC y publica las entradas
   AP. Cada CPU cambia CR3, toma su alias de pila e instala GDT, TSS y
   64 puertas de IDT. R8 identifica el LAPIC y R9 su registro. R10
   apunta al xAPIC. El banco conserva los prestamos del cargador.
3. Cada CPU salva FX, altera XMM0 y restaura su testigo. UD2 provoca
   #UD. El selector 38h provoca #GP. La lectura bajo la pagina de pila
   provoca #PF. Solo se reanuda la instruccion sucesora prevista tras
   comprobar RIP, RSP, CS, SS, IF, DF, marco IST, error y CR2 segun
   corresponda. El doble fallo usa IST2 y detiene el ensayo.

## Dos fuentes de tiempo

El [reloj](../../kernel/cpu/amd/ryzen_5_5600x/local/timer.inc) usa dos
paginas MMIO UC NX fijas del banco Q35. El BSP valida el periodo de
10 ns y configura el comparador 2 del HPET en FED00000h. Envia MSI
periodica a los doce LAPIC por el vector 49 cada 500000 cuentas, 5 ms.
El xAPIC de FEE00000h entrega el vector 48 con divisor 16. Ambos usan
IST3. La configuracion es exclusiva de esta maquina virtual.

Cada CPU mide el avance de su LAPIC con el contador HPET de 64 bits
durante al menos 10 ms. El LAPIC limita la espera de calibracion a
6250000 cuentas. El cociente entero es `cuentas LAPIC * 125000 / delta HPET`.
Se rechazan muestras sin MSI, intervalos de 100 ms o mas y cocientes
fuera de 65000 a 100000. Hay un reintento. Sin muestra valida se
detiene la prueba antes de ejecutar tareas.

El turno nominal es de 1.25 ms. Un disparo local antes de 1 ms se
rechaza. Un pulso HPET anterior a 20 ms devuelve el control sin
consumir el turno. Desde ese plazo, si no hay IRQ local pendiente,
el HPET resuelve la espera o preempta la tarea. El contador de rescates
es independiente del de IRQ locales. Se detiene el disparo, se comprueba
la ausencia de pendiente, se desarma y se emite EOI.

Los buzones usan `STI HLT CLI`. Una segunda IRQ podia entrar despues
de IRETQ y antes del CLI. Ahora se borra IF en el marco de regreso a
ese CLI. El control sin altas comprueba las 512 esperas del BSP, tres
turnos anteriores y el ultimo marco. Un pulso adelantado no reinicia
el plazo. Si se pierden ambas fuentes sigue haciendo falta el monitor
externo. El BSP desactiva el comparador al confirmar las doce retiradas.

## Preempcion por CPU

En [switch.inc](../../kernel/cpu/amd/ryzen_5_5600x/local/switch.inc) la
tarea A ejecuta trabajo acotado. Una IRQ guarda sus 15 registros, los
cinco campos del marco IST y el estado FX. B empieza con pila propia,
registros iniciales definidos y otra imagen FX. Una segunda IRQ guarda
B y devuelve el control al punto interrumpido de A con IF cerrado.
Se contrastan RBX, XMM0, los registros reservados, la pila y el rango
de RIP de cada tarea. El perfil admite x87, MMX y SSE2 con FXSAVE64.
OSXSAVE activo impide la entrada. El ensayo no valida AVX ni migracion.

## Retirada cuando falta un trabajador

El BSP usa XCHG sobre una PTE alineada antes de cada orden de
[MASTER](MASTER-SMP.md). La ventana RO NX apunta inicialmente a la
etiqueta 0 y luego a las paginas 1 a 8. Los doce ejecutores, incluidos
los de reserva, hacen INVLPG y registran el valor antes de acusar.
Los buzones y acuses alineados de un escritor usan memoria WB.

Tras ocho barreras el BSP borra la PTE y publica 9. Cada hilo invalida
y exige #PF por lectura en la direccion exacta. La suma de comprobacion
de fallos pasa de 7 a 11. Si faltan acuses tras 64 esperas, el BSP
envia una sola NMI al primer AP pendiente. IST4 admite la entrada con
IF cerrado. Se comprueban identidad, acuse 8 y orden 9. LOCK BTS
elige entre la ruta ordinaria y la forzada. Una NMI tardia tras la
toma del bit retorna sin repetir el trabajo. El ganador forzado abandona
el contexto previo y exige el mismo #PF antes de estacionarse.

Solo doce retiradas permiten publicar L. Tras 512 esperas adicionales
sin confirmacion se publica T. No se pueden reciclar paginas por haber
enviado una NMI. Un segundo AP bloqueado tambien impide el cierre.

## Coste y limites

| Parte | Bytes RX | Motivo |
|---|---:|---|
| Entrada y topologia | 218 + 363 | Directorio, identidad y seleccion de pila |
| Mapa y tablas locales | 364 + 475 | Raiz comun y estructuras por CPU |
| Excepciones y FX | 376 | Verificar marco y retorno |
| Relojes | 903 | Calibracion, IRQ y rescate |
| Cambio de tarea | 336 | Dos contextos por CPU |
| Ventana | 449 | Invalidacion y retirada por NMI |
| Alta, reparto, barrera y particion | 54 + 68 + 208 + 201 | Trabajo de control |

Los 4015 B cuentan como criticos. Quedan 81 B en este ensayo.
El ELF mide 8944 B. Una pagina RX y 16 paginas de datos ocupan 68 KiB.
El cambio suma 1165 B de codigo y cero paginas. Los 64 KiB autorizados
se reparten entre doce paginas de CPU y cuatro tablas. El BSP aloja
la cabecera en los primeros 320 B de su pagina. Las vistas de pila y
ventana usan alias. Firmware, cargador y MMIO quedan fuera de la reserva.

| Intervalo desde R9, fin excluido | Uso |
|---|---|
| 0 a 1536 | Buzones, historial, medidas, GDT, TSS e IDT |
| 1536 a 2560 | Dos imagenes FX de 512 B alineadas a 16 |
| 2560 a 2736 | IST1, fallo con marco de hasta 48 B |
| 2736 a 2896 | IST2, doble fallo |
| 2896 a 3024 | IST4, NMI con marco y RAX |
| 3024 a 3248 | IST3, marco y registros, 160 B usados |
| 3248 a 3568 | Dos contextos de 160 B |
| 3568 a 3664 | Pila de B, 8 B de retorno |
| 3664 a 3776 | Pila de A y coordinacion, hasta 16 B |

El hueco bajo el alias protege el borde de pagina. No hay guardas
internas entre regiones ni anidamiento arbitrario.

## Reproduccion y semaforos

```powershell
python -B -m tools local_bench
python -B -m tools local_bench --review
```

El [verificador](../../tools/amd/local_contract.py) contrasta dos enlaces,
permisos, dependencias, modulos, sitios especiales, escrituras y destinos
con el [manifiesto](../../kernel/manifest.json). El [banco](../../tools/amd/local_bench.py)
inyecta 28 mutaciones de contrato y ejecuta 30 arranques. La opcion
`--review` recompila y coteja el [registro](../../Reports/amd-local.json).
El campo `timing_fields` define el orden de las medidas por hilo.
Solo `--record` sustituye la evidencia.

| Arranque | IRQ locales | Rescates HPET | NMI forzada | CPU del proceso QEMU |
|---|---:|---:|---:|---:|
| normal | 212 | 0 | 0 | 5.0156 s |
| repeat | 227 | 0 | 0 | 4.9531 s |
| lost_irq | 0 | 225 | 0 | 5.6562 s |
| stuck_ap | 283 | 0 | 1 | 4.8750 s |

El tiempo incluye firmware y emulacion. Los dos arranques normales
midieron entre 77154 y 80928 cuentas LAPIC por turno. Las cifras no
permiten inferir uso de CPU del Ryzen ni latencia de un servicio.

- Verde en QEMU para las dos ejecuciones normales, los temporizadores
  locales silenciados y el AP 11 detenido con IF cerrado. Cada una
  exige 24 cambios de contexto, 96 etiquetas, 440 bloques y doce
  retiradas. La perdida de NMI, dos o mas AP sin acuse, ausencia de
  MSI y restauracion FX omitida deben impedir el exito.
- Amarillo para la ruta CPUID nativa, calibracion en silicio, fallos
  simultaneos de los dos relojes y rendimiento. No hay datos fisicos
  de vatios ni temperatura.
- Rojo para transferir este ELF al Ryzen, iniciar servicios SMP,
  conceder DMA o IRQ de dispositivos y congelar. El ensayo separado
  [amd_pair](../Ring3/SMP-RUST.md) mide el cambio a CPL3 y la revocacion de
  handles con dos servicios Rust. La integracion con USB sigue abierta.

## Variante QEMU: reposo del hermano de MASTER

`python -B -m tools local_bench --idle` enlaza un perfil separado.
`python -B -m tools local_bench --idle --review` revisa el informe guardado.
Los dos ELF anteriores, amd_local y amd_master, no cambian.

Con diez trabajadores el LAPIC 1 (hermano del BSP) no recibe bloques.
Antes de confirmar la reserva, entra en la secuencia STI/HLT ya verificada
de amd_local. Solo registra la generacion si aumenta su contador local de
IRQ o de rescate por HPET. En la ronda siguiente, con once trabajadores,
recibe diez bloques. Son cuatro pares de rondas, con los mismos 110
bloques en cada ronda. Solo LAPIC 1 puede registrar los cuatro reposos
en su mascara privada. El caso idle_no_wake omite la espera en un ELF de
prueba y debe ser rechazado en la primera ronda.

La variante ocupa 4070 B criticos, 55 B mas que amd_local, con 26 B libres.
No aumenta los datos reservados; usa cuatro bytes del registro privado.
No habilita DMA, agrega IRQ ni cambia su manejo. Este experimento fuerza
una espera antes del acuse para probarla; no es la politica de produccion
ni una medida de latencia, consumo o rendimiento fisico.
