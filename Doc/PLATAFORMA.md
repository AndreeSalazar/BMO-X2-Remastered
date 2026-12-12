# Plataforma antes del primer IRQ fisico

## Alcance del hito

| Carril | Evidencia | Limite |
|---|---|---|
| Verde metal visual | [Ocho marcas de 677ffd5](../Reports/metal-677ffd5.json) y hashes coincidentes despues del arranque | Un equipo, una observacion. La foto no registra CR3, tiempos ni los 16 retornos. |
| Verde host | [MADT](../Reports/acpi-host.json) con dos lecturas iguales y seis pruebas Rust | Windows entrega una copia. Falta contrastarla con BMO-X2 en el mismo equipo fisico. |
| Verde QEMU | [Control PIC/PIT](../Reports/boot-cost.json) con 19 sitios sustituidos por UD2 | El camino observado llega al final sin esos OUT. Las instrucciones originales siguen presentes en el ELF de diagnostico. |
| Amarillo | HPET, FACP, MCFG e IVRS tienen cabecera, longitud y checksum validos en el anfitrion | Falta interpretar contenido, alcance y conflictos. |
| Rojo | Usar el perfil fijo Q35 en metal o dar permisos de hardware a partir del informe del host | Ninguna concesion de MMIO, IRQ o DMA. |

## Inventario de lectura

El [adaptador](../tools/inspect_acpi.py) usa
[GetSystemFirmwareTable](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemfirmwaretable)
en el equipo de desarrollo. Exige exactamente una tabla de cada firma del
perfil, longitud de hasta 64 KiB y suma correcta. Repite la lectura y
compara los bytes. Solo entrega la copia de APIC al [lector Rust](../ring3/probes/madt.rs)
por stdin del banco. El informe guarda medidas y huellas, sin tablas crudas.

El lector sigue la [MADT de ACPI 6.5, seccion 5.2.12](https://uefi.org/specs/ACPI/6.5/05_ACPI_Software_Programming_Model.html).
No usa unsafe ni asignacion dinamica en el decodificador. Admite hasta
64 identificadores de CPU habilitada, 8 IOAPIC y 16 fuentes ISA. Omite
registros desconocidos tras validar el tamano y los cuenta. Rechaza
longitudes que no avanzan, APIC activos duplicados, paginas de
control coincidentes, bases GSI duplicadas y rutas ISA ambiguas.
Un checksum valido no acredita que el hardware este disponible.

| Campo observado | Valor | Consecuencia |
|---|---|---|
| Procesadores locales | 12 registros habilitados y 20 deshabilitados | Mantener un BSP. No deducir nucleos fisicos de esos recuentos. |
| IOAPIC | ID 13 con base GSI 0 e ID 14 con base GSI 24 | Verificar la ultima entrada de cada controlador antes de asignar una ruta. |
| Sustituciones ISA | IRQ0 a GSI 2 e IRQ9 a GSI 9 | Identificar fuente, polaridad y disparo antes de habilitar. |
| NMI local | LINT1 universal | Preservar la ruta y validar su manejo antes de usar la plataforma. |

El objeto Rust sin enlazar tiene 1942 B en secciones ejecutables con
el compilador registrado y el inventario ocupa 336 B en el banco x64.
Faltan enlace, pila y medicion de ejecucion como servicio. Coste adicional
en la imagen de destino actual de 0 B. No se incluye el adaptador Windows
en el sistema. Los datos obtenidos son referencia y no deben compilarse
como direcciones fijas ni conceder autoridad.

## Perfil de arranque independiente

Verde para [seis ensayos en QEMU](../Reports/platform.json). Amarillo
para entrega en hardware fisico. La [imagen de plataforma](../kernel/platform/boot.asm)
no sustituye al diagnostico de ocho marcas. Tampoco incluye el servicio
USB del banco Q35 ni necesita archivos ACPI del anfitrion.

| Marca | Condicion alcanzada |
|---|---|
| 1 turquesa | Entrada UEFI, pila BSP y primera escritura de pantalla |
| 2 verde | MADT localizada y copiada, nuevo CR3 publicado |
| 3 verde | GDT, IDT, TSS, FX y puerta SYSCALL preparados |
| 4 verde | El cliente Rust llego a INVOKE y la copia ya no esta mapeada |
| 5 verde | Una IRQ local atendida, fuente parada y ventana MMIO retirada |
| 6 verde | Rust reanudo tras WAIT y la lectura retirada provoco #PF 4 en IST1 |

Las marcas son acumulativas. Los fallos antes del siguiente dibujo
pueden tener causas distintas. Solo el monitor de QEMU comprueba las
tablas y marcos. Una foto no permite deducir el vector ni la latencia.

### Descubrimiento y prestamo

El perfil solicita [Limine base 4](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md)
para disponer del RSDP virtual y del mapa directo de regiones ACPI. Se
confia en el cargador para sus punteros de entrega. Antes de sustituir
CR3, [tables.inc](../kernel/platform/tables.inc) comprueba limites, sumas
y contencion unica en memoria ACPI recuperable, NVS o reservada mapeada.
Se esperan RSDP de 36 B, revision 2 o mayor, direccion alineada a 4 B,
XSDT con hasta 128 enlaces y una MADT de 44 a 4096 B. Se verifican las
dos sumas RSDP, XSDT y MADT, incluida la copia. Las cabeceras ajenas
solo se leen para reconocer la firma. No se interpreta AML ni se sigue
RSDT. El mapa admite hasta 1024 entradas. No se considera autenticado
por el checksum. El cargador y el firmware siguen en la base de confianza.

El cliente [Rust freestanding](../ring3/probes/platform.rs) recibe un
prestamo inicial R/NX de una pagina limpia con la copia de MADT. La
[puerta](INVOKE.md#perfil-aislado-de-plataforma) evita que el cliente
elija una direccion fisica, le entrega solo esa copia y retira primero
los derechos antes de invalidar la traduccion. Se reutiliza el lector
[MADT](../ring3/probes/madt.rs) probado en host. Si quedan registros sin
interpretar o la base local es incompatible, la sonda Rust se detiene
antes de solicitar WAIT. El kernel valida por separado la base local.
La identificacion de la plataforma completa sigue pendiente.

### Temporizador local

El [reloj NASM](../kernel/platform/tick.inc) admite un BSP xAPIC con base
0xfee00000 confirmada por MADT e IA32_APIC_BASE, APIC habilitado, PAT
compatible, LVT de temporizador enmascarada y sin peticiones pendientes
ni en servicio. Se usa una ventana supervisora RW/NX con tipo UC. No se
habilita x2APIC. El temporizador local evita depender de IRQ0 externa.
La referencia de registros es el [manual de sistema AMD64](https://docs.amd.com/v/u/en-US/24593_3.44_APM_Vol2).

WAIT consume el handle antes de armar una cuenta de 65536 con divisor
16. Se limita la espera a 1048576 iteraciones PAUSE con IF activo.
La entrega entra por el vector 224 en IST3. Se comprueban marco CPL0,
RIP en la ventana, ISR y cuenta vencida antes del EOI. Se borra IF
en el marco de vuelta. Se detiene la cuenta, se restauran divisor,
LVT, SVR y la configuracion de LINT0 si era ExtINT, y se retira el
mapeo local. No se reanuda la cuenta enmascarada previa del firmware.
Es una sonda terminal. Una excepcion inesperada termina en HLT. La
limpieza se prueba para entrega normal y agotamiento de la espera.

El plazo es de iteraciones, sin calibrar a segundos. Se usa espera
activa limitada para no colgar el ensayo si falta la IRQ. No es el
reposo del planificador definitivo. No se programa PIC, PIT ni IOAPIC.
El segundo procesador anunciado en el caso dual no ejecuta el kernel.

### Coste y verificacion

- 2925 B NASM en una pagina RX. El [manifiesto](../kernel/manifest.json)
  asigna cada intervalo a un modulo. El mayor ocupa 724 B y la entrada
  239 B. El [verificador](../tools/platform_contract.py) exige dos enlaces
  iguales, control de dependencias, cinco segmentos, las 256 puertas IDT,
  instrucciones, destinos, escrituras, sitios especiales y hashes.
- 52 KiB de datos presupuestados en 13 paginas. Estado, tres pilas,
  siete paginas de tablas, IDT y copia MADT. El codigo Rust de 1912 B y
  su pila ocupan otras dos paginas. Total reservado de 16 paginas o
  64 KiB. El archivo ocupa 25368 B. Las ventanas prestadas de pantalla
  y APIC no son RAM privada. La pantalla usa 19 paginas del banco y
  27648 B de escrituras si se dibujan las seis marcas.
- La pila inicial usa hasta 16 B en el recorrido de tablas. La puerta
  guarda 40 B de marco y 24 B de registros antes de llamar al dibujo,
  72 B con CALL. IST3 comienza 1024 B por debajo del extremo BSP y
  recibe 40 B. IST1 recibe 48 B y usa otros 8 B en el dibujo.
- El tiempo comunicado incluye el arranque virtual y el sondeo del
  anfitrion. Sin medidas de potencia, temperatura ni latencia fisica.

El [banco](../tools/platform_bench.py) verifica 3584 entradas tras
retirar la copia y la ventana APIC. Con el mismo ELF se prueban una y
dos CPU anunciadas. Se exige que cambie tanto el testigo en la pila Rust
como la huella de MADT. Los controles negativos no se distribuyen.

| Caso | Evidencia |
|---|---|
| native y dual | KARTP, seis marcas, una IRQ, reloj parado, retorno y #PF esperado |
| no_rsdp | K!, sin respuesta RSDP, CR3 anterior |
| bad_copy | K!, copia omitida, rechazo antes de publicar el mapa |
| wrong_token | KAX, WAIT denegado, permiso correcto intacto y cero IRQ |
| timeout | KARC, cuenta inicial cero, salida acotada y sin ventana MMIO |

## Siguiente prueba de plataforma

1. Contrastar en el mismo equipo el inventario y las marcas del nuevo
   ELF. El arranque fisico conservado corresponde al perfil anterior.
   Una diferencia de firmware se registra antes de ampliar el contrato.
2. Calibrar plazos y ensayar cancelacion, entrega tardia, reposo sin
   espera activa, rutas NMI y fallos durante la retirada. Para IRQ
   externas faltan los rangos de pines, polaridad, disparo y reservas.
3. Antes de USB en metal validar IVRS, grupos, alias y retirada de DMA.
   Integrar IPC, reinicio con handles nuevos y pruebas de resistencia.

## Reproduccion

Desde el directorio del proyecto con las dependencias del banco y el
target Rust instalado. El primer comando requiere Windows y el perfil de
cinco tablas. La comprobacion historica requiere el commit 677ffd5 local.

```text
python -B tools/inspect_acpi.py
python -B tools/checkpoint.py --whpx
python -B tools/diagnostic.py build/host/uefi-XXXXXXXX
python -B tools/check_boot.py A:/EFI/BMO-X2
python -B tools/platform_bench.py --record
```

Sustituir el directorio de ejemplo por la primera corrida que muestra el
checkpoint. El cuarto comando es de lectura y tambien acepta el directorio
EFI/BMO-X2 de la prueba positiva. Contrasta las huellas con los informes
registrados y ejecuta nueve mutaciones en memoria. La comprobacion de
la foto conserva la revision humana original. Para renovar informes usar
`--record` en los tres primeros comandos segun corresponda. Conservar la
evidencia de cada equipo y revision por separado.

El quinto prepara unicamente el perfil positivo bajo
`build/platform-BMO-X2_R/<12 caracteres del SHA-256>/EFI/BMO-X2`.
La ruta se imprime al terminar. No instala ningun archivo en la unidad
de arranque ni cambia el firmware.
