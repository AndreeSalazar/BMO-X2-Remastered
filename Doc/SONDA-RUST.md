# SONDA 04 / MASTER y dos servicios Rust

**Estado qemu** para `ryzen_rust`. La [SONDA 03](SONDA-IPI.md) ya tiene
evidencia fisica del arranque de doce hilos y 88 acuses. La 04 necesita
su propia foto. Este ELF es una prueba terminal sin teclado ni escritorio.

## Prueba en la placa

Seleccionar **BMO-X2_R**. Limine presenta MASTER + RUST 04 durante dos
segundos. Fotografiar el panel entero aun si hay rechazo. Tras la foto
reiniciar con el boton fisico. No hay registro en disco ni telemetria
externa. Si el panel inicial no cambia, fotografiar y reiniciar. Un AP
sin publicar puede quedar esperando en Limine y una IRQ local perdida
puede dejar una CPU en HLT. No hay vigilancia externa en esta sonda.

![Panel de referencia capturado en QEMU](../Reports/ryzen-rust.png)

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

## Cadena de comprobacion

1. La [entrada](../kernel/cpu/amd/ryzen_5_5600x/services/entry.inc)
   conserva CR3 y acota el prestamo GOP. El [inventario](../kernel/metal/acpi.inc)
   verifica mapa, RSDP, XSDT y sumas de control. La
   [validacion de placa](../kernel/cpu/amd/ryzen_5_5600x/services/board.inc)
   exige xAPIC FEE00000h y HPET FED00000h confirmados por firmware,
   ventanas compatibles y ELF de 28 paginas en reserva de tipo 6.
   Otras ubicaciones se rechazan. El directorio MP usa los controles
   de la 03 sobre memoria del cargador y publica por CMPXCHG.
2. Los doce puestos comprueban CPUID, APIC, PAT, WP, NX y SYSCALL.
   Se usan paginas separadas, TSS, IST y alias de pila con guarda.
   El [reloj](../kernel/cpu/amd/ryzen_5_5600x/services/clock.inc) exige
   HPET de 64 bits y comparadores sin interrupciones. Solo habilita
   el contador principal si estaba parado. No programa comparadores,
   MSI ni IOAPIC. Cada LAPIC usa 40000h cuentas con divisor 16.
   Se exige un pulso antes del alta. El plazo de WAIT vale 25 millones
   de cuentas HPET y el de servicio 50 millones. Para obtener segundos
   multiplicar las cuentas por el periodo en fs y dividir entre 10^15.
3. El [par de Rust](MASTER-RUST.md) opera con las mismas dos puertas,
   sin autoridad por identidad. LAPIC 2 espera que 4 llegue al bloqueo
   o cause baja. Solo una IPI con marco de WAIT registrado incrementa
   el recibo. La segunda apertura invierte los papeles tras la limpieza.
4. El BSP comprueba resultados y acuses. Solo el BSP recupera el mapa
   inicial y dibuja el panel. No se prepara transicion al escritorio ni
   se restauran los relojes para continuar con otro sistema.

## Presupuesto y semaforos

| Recurso | Coste | Uso |
|---|---:|---|
| NASM critico | 3796 B | Entrada, CPU, tablas, excepciones, reloj y cambio de dominio. Margen 300 B |
| NASM auxiliar | 3426 B | Canal, barreras, inventario y panel. Total 7222 B de 8192 B |
| Datos de Ring 0 | 92 KiB | Doce paginas de CPU y once de tablas. Los cuatro primeros prefijos de 480 B alojan la entrega, estado y glifos |
| Rust | 606 B | Una pagina RX compartida, dos pilas privadas RW NX. 80 B de pila comprobados por instancia |
| RAM reservada | 112 KiB | 100 KiB de Ring 0 y 12 KiB de Ring 3. ELF de 32744 B |
| Pantalla prestada | 589824 B por dibujo | 512 por 288 pixeles de 32 bits. No se suma a la reserva |

- Verde en QEMU para 25 arranques, dos enlaces iguales y 50 mutaciones.
  El [banco](../tools/amd/rust_probe.py) contrasta pixeles de QMP con
  valores de RAM. En cierre normal revisa 5632 entradas, doce HLT,
  CR3, pilas, borrado, dos sesiones y cuatro recibos. Los dos casos
  normales consumieron 10.4844 y 10.3125 segundos de CPU del proceso
  completo con firmware y emulacion. Sin medidas de vatios ni grados.
- Amarillo para la placa hasta recibir evidencia. QEMU avisa sobre
  SMT del modelo sintetico. El reloj local marca turnos sin calibracion
  de rendimiento. En lost_ipi se agotaron los plazos y se completo la
  retirada. En no_receipt las sumas eran correctas y se denego exito.
- Rojo para congelacion, DMA, USB y mezcla con el perfil unificado.
  No se concede acceso a PCI ni a dispositivos desde los servicios.

## Reproduccion y retorno

```powershell
python -B -m tools rust_probe
python -B -m tools rust_probe --review --media A:/
python -B -m tools review_ring0
```

El primero arranca controles en volumenes virtuales. El segundo verifica
el [informe](../Reports/ryzen-rust.json), el
[contrato](../kernel/cpu/amd/ryzen_5_5600x/contracts/rust-sites.json)
y el volumen sin escribir. Solo el ELF normal pertenece al medio fisico.
La copia local de retorno esta en
`build/host/respaldo-ipi03-ff64e32/EFI/BMO-X2`. Para volver, restaurar
entry.elf y limine.conf desde esa carpeta y comprobar el destino con
`python -B -m tools survey_bench --ipi --review --media A:/`.
El cargador y la entrada UEFI se conservan.
