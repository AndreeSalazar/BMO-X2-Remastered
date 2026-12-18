# SONDA 04B / MASTER y dos servicios Rust

**Estado metal para 04B en un arranque del Ryzen 5 5600X.** Tras la
[03](SONDA-IPI.md), el [panel fotografiado](../../Reports/metal-4e53616.png)
confirma dos parejas, 126 lotes, las dos sumas y doce altas y bajas. El
[registro](../../Reports/metal-4e53616.json) conserva la foto por SHA256,
las 20 palabras, el commit y las tres huellas cotejadas en A: tras la prueba.
El informe de QEMU conserva su propio estado. Prueba terminal sin DMA.
La [recuperacion](../Ring3/RESIDENTE.md) exige una prueba aparte.

En la segunda apertura hubo 193 llamadas por servicio e IPI de WAIT
0 y 1. Ambos puestos contaron siete pulsos locales acumulados. ACPI y
MMIO coinciden en 10228201h. PASO 6 y DATO 7 acreditan avance del HPET.

## Que revelo el primer arranque

La [foto original](../../Reports/metal-d23af90.png) y su
[transcripcion](../../Reports/metal-d23af90.json) muestran fase 06,
estado 58 y mascara FFF. MADT describe doce hilos. No hay altas,
llamadas ni recibos de servicios. El periodo 0429B17Eh equivale a
69841278 fs y pasa el filtro. El estado 58 es un rechazo interno
generico. Por si solo no identifica la instruccion.

La tabla HPET del [inventario del anfitrion](../../Reports/ryzen-host.json)
anuncia 10228201h. El bit 13 a cero indica un contador de 32 bits
([especificacion HPET, p. 11](https://www.intel.com/content/dam/www/public/us/en/documents/technical-specifications/software-developers-hpet-spec-1-0a.pdf#page=11)).
La 04 exigia ese bit a uno al leer el dispositivo. Es la primera causa
probable tras aceptar el periodo. Faltaba la lectura directa en la foto.
La 04B conserva ambos identificadores y no presupone que coincidan.

## Reproduccion de la 04B

La [SONDA 05](SONDA-05.md) es la sucesora. Estas instrucciones de
arranque y cotejo solo corresponden al medio con la 04B restaurada.

Seleccionar **BMO-X2_R**. Limine presenta MASTER + RUST 04B durante dos
segundos. Fotografiar el panel entero aun si hay rechazo. Tras la foto
reiniciar con el boton fisico. No hay registro en disco ni telemetria
externa. Si el panel inicial no cambia, fotografiar y reiniciar. Un AP
sin publicar puede quedar esperando en Limine y una IRQ local perdida
puede dejar una CPU en HLT. No hay vigilancia externa en esta sonda.

![Panel de referencia capturado en QEMU](../../Reports/ryzen-rust.png)

| Fila | Resultado esperado en hexadecimal |
|---|---|
| FASE ESTADO | 00000009 00000052. El 52 representa R en ASCII. Solo vale con el pie de exito |
| MADT HPET | FFF y periodo del contador en femtosegundos. La segunda columna puede variar |
| ALTA BAJA | FFF FFF. Los doce puestos se presentaron y confirmaron la segunda recarga |
| SUMA 1 A B | 85C06080 en ambos puestos |
| SUMA 2 A B | C4C06080 en ambos puestos |
| CALLS A B | C1 por servicio de la segunda apertura. Son 193 llamadas |
| TICKS A B | Pulsos locales acumulados en LAPIC 2 y 4. Ambos deben avanzar |
| IPI WAIT | Despertares por vector 50 en WAIT de la segunda apertura. Se exige al menos uno en B en cada apertura |
| ACPI MMIO | ID del bloque HPET en la tabla y en el registro real. Cero si no se ha leido o si se leyo cero |
| PASO DATO | 6 y el primer avance medido por el BSP. No es una frecuencia |
| Pie | FIN / RUST 126 LOTES OK |

Los dos contadores de IPI pueden diferir. El numero de mensajes es fijo
y una palabra disponible antes de WAIT no requiere un despertar. Las
sumas muestran los 32 bits bajos. El BSP tambien coteja el bit 32 del
resultado completo que identifica al coordinador.

### Si el panel indica PARADA

- 2 indica que se revisaba ACPI. 3 corresponde a MADT y 4 a HPET.
  5 indica que se comprobaba la reserva del ELF.
- 8 con alta cero corresponde al directorio MP o la admision de CPU.
  6 corresponde al reloj y a la preparacion de los doce puestos.
  7 identifica la primera pareja y 8 con alta completa la segunda.
- El estado 43 indica rechazo de CPU, 44 baja de la pareja, 54 espera
  agotada y 58 fallo interno. Un estado 52 con fase 8 sigue siendo
  rechazo. El cierre de ambas parejas por si solo no acredita su trabajo.
- El dibujo inicial con guiones y una pantalla sin dibujo no localizan
  por si solos una causa. No repetir en bucle ni usar el ELF de Q35.

Dentro de la fase 06, PASO corresponde al BSP. Un AP tambien puede
provocar la parada. DATO registra la ultima muestra de ese paso.

| PASO | DATO y condicion que se comprueba |
|---|---|
| 0 | El BSP aun no inicio las lecturas del HPET |
| 1 | Periodo en fs. Debe estar entre 1000000 y 100000000 |
| 2 | Capacidades. La revision del byte bajo debe ser distinta de cero |
| 3 | Configuracion del comparador inspeccionado. El bit 2 debe estar a cero |
| 4 | Configuracion general. Se admite 0 o 1, nunca el modo legado |
| 5 | Muestra inicial. Como maximo 65536 intentos para confirmar avance positivo |
| 6 | Delta aceptado. Si falta el alta, revisar pulsos locales y estado de cada CPU |

## Cadena de comprobacion

1. La [entrada](../../kernel/cpu/amd/ryzen_5_5600x/services/entry.inc)
   conserva CR3 y acota el prestamo GOP. El [inventario](../../kernel/metal/acpi.inc)
   verifica mapa, RSDP, XSDT y sumas de control. La
   [validacion de placa](../../kernel/cpu/amd/ryzen_5_5600x/services/board.inc)
   exige xAPIC FEE00000h y HPET FED00000h confirmados por firmware,
   ventanas compatibles y ELF de 28 paginas en reserva de tipo 6.
   Otras ubicaciones se rechazan. El directorio MP usa los controles
   de la 03 sobre memoria del cargador y publica por CMPXCHG.
2. Los doce puestos comprueban CPUID, APIC, PAT, WP, NX y SYSCALL.
   Se usan paginas separadas, TSS, IST y alias de pila con guarda.
   El [reloj](../../kernel/cpu/amd/ryzen_5_5600x/services/clock.inc) exige
   HPET de 32 o 64 bits y comparadores sin interrupciones. Solo habilita
   el contador principal si estaba parado. No programa comparadores,
   MSI ni IOAPIC. Cada LAPIC usa 40000h cuentas con divisor 16.
   Se exige un pulso antes del alta. El plazo de WAIT vale 25 millones
   de cuentas HPET y el de servicio 50 millones. Para obtener segundos
   multiplicar las cuentas por el periodo en fs y dividir entre 10^15.
   Se lee la mitad baja en los diez sitios. El tiempo transcurrido es
   (ahora - inicio) modulo 2^32. El inicio y la muestra deben distar
   menos de una vuelta completa, unos 300 s con el periodo observado.
   El avance inicial y el de IRQ deben ser menores que media vuelta.
   Con ese periodo los plazos de WAIT y de servicio son 1.746 y 3.492 s.
3. El [par de Rust](../Ring3/MASTER-RUST.md) opera con las mismas dos puertas,
   sin autoridad por identidad. LAPIC 2 espera que 4 llegue al bloqueo
   o cause baja. Solo una IPI con marco de WAIT registrado incrementa
   el recibo. La segunda apertura invierte los papeles tras la limpieza.
4. El BSP comprueba resultados y acuses. Solo el BSP recupera el mapa
   inicial y dibuja el panel. No se prepara transicion al escritorio ni
   se restauran los relojes para continuar con otro sistema.

## Presupuesto y semaforos

| Recurso | Coste | Uso |
|---|---:|---|
| NASM critico | 3879 B | Entrada, CPU, tablas, excepciones, reloj y cambio de dominio. Margen 217 B |
| NASM auxiliar | 3447 B | Canal, barreras, inventario y panel. Total 7326 B de 8192 B |
| Datos de Ring 0 | 92 KiB | Doce paginas de CPU y once de tablas. Los cuatro primeros prefijos de 480 B alojan la entrega, estado y glifos |
| Rust | 606 B | Una pagina RX compartida, dos pilas privadas RW NX. 80 B de pila comprobados por instancia |
| RAM reservada | 112 KiB | 100 KiB de Ring 0 y 12 KiB de Ring 3. ELF de 32768 B |
| Pantalla prestada | 688128 B por dibujo | 512 por 336 pixeles de 32 bits. No se suma a la reserva |

- Verde en QEMU para 32 arranques, dos enlaces iguales y 56 mutaciones.
  El [banco](../../tools/amd/rust_probe.py) contrasta pixeles de QMP con
  valores de RAM. En cierre normal revisa 5632 entradas, doce HLT,
  CR3, pilas, borrado, dos sesiones y cuatro recibos. Los dos casos
  normales consumieron 10.625 y 10.4844 segundos de CPU del proceso
  completo con firmware y emulacion. Sin medidas de vatios ni grados.
- Verde en controles de QEMU. ryzen32 sustituye el ID y periodo
  leidos por los valores del anfitrion y la foto. La frecuencia de QEMU
  sigue igual. wrap fuerza inicios en FFFFFFF0h para progreso, LAPIC y
  WAIT. expired_wrap fuerza FC000000h en la entrada y debe revocar al
  cruzar cero. Otros cinco arranques fuerzan rechazo en los pasos 1 a 5.
- Amarillo para repetibilidad y recuperacion en placa. QEMU avisa sobre
  SMT del modelo sintetico. El reloj local marca turnos sin calibracion
  de rendimiento. En lost_ipi y no_receipt las sumas eran correctas
  y se denego exito por falta de recibos.
- Rojo para congelacion, DMA, USB y mezcla con el perfil unificado.
  No se concede acceso a PCI ni a dispositivos desde los servicios.

## Reproduccion y retorno

```powershell
python -B -m tools rust_probe
python -B -m tools rust_probe --review --media A:/
python -B -m tools review_ring0
```

El primero arranca controles en volumenes virtuales. El segundo verifica
el [informe](../../Reports/ryzen-rust.json), el
[contrato](../../kernel/cpu/amd/ryzen_5_5600x/contracts/rust-sites.json)
y el volumen sin escribir. Solo el ELF normal pertenece al medio fisico.
La copia de la 04 rechazada se guarda en
`build/host/respaldo-rust04-d23af90/EFI/BMO-X2` para comparar.
La copia de retorno a la ultima sonda con exito fisico esta en
`build/host/respaldo-ipi03-ff64e32/EFI/BMO-X2`. Para volver, restaurar
entry.elf y limine.conf desde esa carpeta y comprobar el destino con
`python -B -m tools survey_bench --ipi --review --media A:/`.
El cargador y la entrada UEFI se conservan.
