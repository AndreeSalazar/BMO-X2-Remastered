# Plataforma antes del primer IRQ fisico

El [perfil integrado de entrada](../Dispositivos/ENTRADA-IPC.md) ejecuta su propio
[inventario ACPI y PCI](../Metal/INVENTARIO-ACPI.md), turnos xAPIC,
rescate HPET, INTx, IPC y cancelacion entre procesos en un solo ELF.
Este documento conserva el banco independiente de descubrimiento ACPI
y sus vectores propios. Sus resultados no se suman a los del perfil USB.

## Alcance del hito

| Carril | Evidencia | Limite |
|---|---|---|
| Verde metal visual | [Ocho marcas de 677ffd5](../../Reports/metal-677ffd5.json) y hashes coincidentes despues del arranque | Un equipo, una observacion. La foto no registra CR3, tiempos ni los 16 retornos. |
| Verde host | [MADT](../../Reports/acpi-host.json) con dos lecturas iguales y seis pruebas Rust | Windows entrega una copia. Falta contrastarla con BMO-X2 en el mismo equipo fisico. |
| Verde QEMU | [Control PIC/PIT](../../Reports/boot-cost.json) con 19 sitios sustituidos por UD2 | El camino observado llega al final sin esos OUT. Las instrucciones originales siguen presentes en el ELF de diagnostico. |
| Amarillo | HPET, FACP, MCFG e IVRS tienen cabecera, longitud y checksum validos en el anfitrion | Falta interpretar contenido, alcance y conflictos. |
| Rojo | Usar el perfil fijo Q35 en metal o dar permisos de hardware a partir del informe del host | Ninguna concesion de MMIO, IRQ o DMA. |

## Inventario de lectura

El [adaptador](../../tools/platform/inspect_acpi.py) usa
[GetSystemFirmwareTable](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemfirmwaretable)
en el equipo de desarrollo. Exige exactamente una tabla de cada firma del
perfil, longitud de hasta 64 KiB y suma correcta. Repite la lectura y
compara los bytes. Solo entrega la copia de APIC al [lector Rust](../../ring3/probes/madt.rs)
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

Verde para [diecinueve ensayos en QEMU](../../Reports/platform.json). Amarillo
para entrega en hardware fisico. La [imagen de plataforma](../../kernel/platform/boot.asm)
no sustituye al diagnostico de ocho marcas. Tampoco incluye el servicio
USB del banco Q35 ni necesita archivos ACPI del anfitrion.

| Marca | Condicion alcanzada |
|---|---|
| 1 turquesa | Entrada UEFI, pila BSP y primera escritura de pantalla |
| 2 verde | FADT y HPET validadas y MADT copiada, nuevo CR3 publicado |
| 3 verde | GDT, IDT, TSS, FX y puerta SYSCALL preparados |
| 4 verde | B fue retirado y A revoco la copia por INVOKE |
| 5 verde | Plazo cumplido tras la cancelacion, fuente parada y ventana MMIO retirada |
| 6 verde | Rust reanudo tras WAIT y la lectura retirada provoco #PF 4 en IST1 |

Las marcas son acumulativas. Los fallos antes del siguiente dibujo
pueden tener causas distintas. Solo el monitor de QEMU comprueba las
tablas y marcos. Una foto no permite deducir el vector ni la latencia.

### Descubrimiento y prestamo

El perfil solicita [Limine base 4](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md)
para disponer del RSDP virtual y del mapa directo de regiones ACPI. Se
confia en el cargador para sus punteros de entrega. Antes de sustituir
CR3, [tables.inc](../../kernel/platform/tables.inc) comprueba limites, sumas
y contencion unica en memoria ACPI recuperable, NVS o reservada mapeada.
Se esperan RSDP de 36 B, revision 2 o mayor, direccion alineada a 4 B,
XSDT con hasta 128 enlaces y una MADT de 44 a 4096 B. Se verifican las
dos sumas RSDP, XSDT, FADT, HPET y MADT, incluida la copia de MADT. Las cabeceras ajenas
solo se leen para reconocer la firma. No se interpreta AML ni se sigue
RSDT. El mapa admite hasta 1024 entradas. No se considera autenticado
por el checksum. El cargador y el firmware siguen en la base de confianza.

El cliente [Rust freestanding](../../ring3/probes/platform.rs) recibe un
prestamo inicial R/NX de una pagina limpia con la copia de MADT. La
[puerta](../INVOKE.md#perfil-aislado-de-plataforma) evita que el cliente
elija una direccion fisica, le entrega solo esa copia y retira primero
los derechos antes de invalidar la traduccion. Se reutiliza el lector
[MADT](../../ring3/probes/madt.rs) probado en host. Si quedan registros sin
interpretar o la base local es incompatible, la sonda Rust se detiene
antes de solicitar WAIT. El kernel valida por separado la base local.
La identificacion de la plataforma completa sigue pendiente.

### Dos espacios fijos

El [cambio de espacio](../../kernel/platform/peer.inc) ocurre durante el primer
INVOKE valido de A, antes de retirar el prestamo. IF sigue a cero. El BSP
conserva los niveles superiores y sustituye la entrada 2 del directorio
de usuario. Recarga CR3 en ambas direcciones con PCIDE y PGE apagados.
La raiz por si sola no identifica al cliente.

| VA de usuario | A | B |
|---|---|---|
| 0x400000 | Marco 12 RX | Mismo codigo Rust RX |
| 0x401000 | Guarda ausente | Guarda ausente |
| 0x402000 | Marco 13 RW/NX | Marco 18 RW/NX, inicialmente a cero |
| 0x404000 | Marco 14 R/NX hasta retirar | Ausente |

Los marcos se numeran desde la base fisica del ELF. A deja su inventario
en pila y en XMM0. B registra el XMM0 inicial, lo sobrescribe, escribe
0xb002 en su pila e intenta retirar el token vigente de A. Comprueba -2 y
lee la direccion ausente. Solo el #PF 4 en 0x400845 con CR2=0x404000 y
marco CPL3 valido permite volver a A. Quedan desconectadas la PT de B y su
pila hasta la siguiente instancia. A completa la retirada y deja en
pila el XMM0 restaurado antes del #PF final. El banco compara ambos testigos.

Los controles de lectura supervisora y escritura RX detienen el ensayo.
Esta primera transferencia sigue siendo cooperativa.

### Planificador minimo con preempcion

El [planificador NASM](../../kernel/platform/schedule.inc) alterna dos
contextos en el BSP. Empieza despues de la cancelacion valida y acaba
cuando A entra en WAIT para recogerla. Esta ventana separa el tiempo
de reparto de CPU del plazo posterior de 100 ms. No hay una tercera
syscall, un token de planificador ni una concesion de hardware.

1. El primer B ya fallo y nunca tuvo derechos. Con IF=0 y su PT fuera del
   directorio activo, Ring 0 abre un alias supervisor RW/NX del marco 18.
   Conserva 24 B de evidencia en estado privado, limpia los 4096 B,
   retira el alias y ejecuta INVLPG. La nueva instancia B2 usa la misma
   PT con una pila limpia, registros a cero, FX inicial y sin handles.
2. Al retornar a A, IRETQ activa IF en CPL3. La puerta SYSCALL lo borra
   con FMASK. El xAPIC en modo de un disparo usa el vector 226 y una
   cuenta de `period >> 4`, unos 6,25 ms nominales. El comparador HPET
   cubre cada turno a 50 ms por el vector 208. Ninguno concede un evento.
3. IST3 exige reloj activo, origen, marco CPL3, IF y selectores validos.
   El kernel limpia DF, guarda 15 registros de 64 bits y los cinco campos
   de IRETQ, desarma ambas fuentes, comprueba pendientes y envia EOI.
   Cada RIP debe pertenecer a una instruccion de su ventana Rust con el
   RSP correspondiente. El verificador reconstruye las mascaras del
   binario de usuario. El cambio guarda FX, selecciona la otra PT,
   recarga CR3, cambia el propietario, rearma y restaura registros.
4. A calcula 16777216 pasos de una recurrencia de 32 bits. El anfitrion
   comprueba el resultado por composicion en 24 pasos. B2 incrementa
   R12 en un bucle sin llamadas. El banco exige al menos dos
   turnos de cada uno, compara R12 con la pila y revisa XMM0, RIP y RSP.
   El numero de turnos varia con la velocidad de emulacion.
5. Al volver a WAIT de A se desarman las fuentes, con IF=0. B2 queda
   listo fuera del mapa activo. Si llega otra IRQ de turno tras 128
   cambios, se cierra el reloj y se detiene el ensayo sin acreditar WAIT.

Verde en QEMU para esta ventana cerrada. Quedan en amarillo la
preempcion de otros programas, el coste por cambio en metal y el paso
de bloqueado a listo cuando compiten eventos. Rojo para habilitar este
perfil en un equipo sin validar las dos fuentes de interrupcion.

### Fallo de B2 durante WAIT de A

La [ruta de espera](../../kernel/platform/blocked.inc) se activa con el
segundo token 0x20005. A ya recogio la cancelacion del primero y probo
que el token viejo falla. Solo el primer disparo de la nueva espera
puede entregar la CPU a B2. No hay cesion si se agota el cupo de turnos.

| Estado de la espera | Condicion y efecto |
|---|---|
| 0, inactiva | A puede pedir WAIT con un token vigente |
| 1, pendiente | El kernel consume el derecho y prepara el disparo |
| 2, B2 en CPU | Con los dos relojes armados, A queda bloqueado y se reanuda el marco de B2 |
| 3, reloj a cargo | B2 queda fuera del mapa. Volver a dormir si falta tiempo |
| 4, completada | El contador PM valido el plazo. Solo ahora A puede recibir el evento |

En la sonda Rust, R15 es un bit reservado para distinguir el ultimo
turno de B2. Al activarlo, el cliente lee la pagina retirada. IST1
exige propietario 2, #PF 4, CR2=0x404000, RIP=0x400926, selectores,
IF y pila esperados. B2 carece de permisos y se retira. A recupera PT
y FX, y el BSP duerme con el reloj original. El fallo no acredita un
evento ni reinicia la cuenta. El #PF posterior de A en 0x4000af es otra
comprobacion independiente.

Los controles de bucle cambian solo el salto condicional de B2 por
uno incondicional. Si el reloj interrumpe a B2, IST3 comprueba el
marco de usuario, guarda el desplazamiento de RIP observado y retira
esa instancia. Ring 0 reconstruye el marco CPL0 de retorno a CLI y
ejecuta la ruta comun de EOI y medicion. El banco contrasta el RIP
original con el contador R12 y las dos pilas. La imagen no ofrece una
API publica de notificacion por R15. Faltan la recuperacion general de
excepciones y la cancelacion por otro proceso.

### Temporizador local

El [reloj NASM](../../kernel/platform/tick.inc) admite un BSP xAPIC con base
0xfee00000 confirmada por MADT e IA32_APIC_BASE, APIC habilitado, PAT
compatible, LVT de temporizador enmascarada y sin peticiones pendientes
ni en servicio. Se usa una ventana supervisora RW/NX con tipo UC. No se
habilita x2APIC. El temporizador local evita depender de IRQ0 externa.
La referencia de registros es el [manual de sistema AMD64](https://docs.amd.com/v/u/en-US/24593_3.44_APM_Vol2).

La [FADT de ACPI](https://uefi.org/specs/ACPI/6.5/05_ACPI_Software_Programming_Model.html)
debe ser unica, tener entre 220 y 4096 B y anunciar el contador PM de
cuatro bytes de Q35 en el puerto 0x608. Se rechaza hardware reducido
y una direccion extendida incompatible. El verificador admite dos
sitios IN EAX, DX precedidos por carga de este puerto fijo. El banco
no acepta una direccion arbitraria del firmware.

La [calibracion](../../kernel/platform/sleep.inc) arma tres veces el APIC con
2097152 cuentas y divisor 16. Mide desde la programacion hasta el
despertar con el [contador PM a 3579545 Hz](https://uefi.org/specs/ACPI/6.5/04_ACPI_Hardware_Specification.html).
La resta usa los 24 bits bajos. Admite un cruce del contador dentro del
intervalo y presupone menos de una vuelta completa. Solo acepta de
3580 a 1789772 ticks PM por muestra. Para 100 ms se programa
`ceil(2097152 * 357956 / mediana)`, con la mediana de las tres muestras
en ticks PM. El objetivo
incluye un tick para la fase del reloj. La estimacion incluye latencia
de interrupcion y costes del emulador.

El [cliente Rust](../../ring3/probes/platform.rs) cancela una alarma de un
cuarto de la cuenta calculada. Con IF a cero, Ring 0 retira derechos,
enmascara el vector 225, captura el remanente y detiene la cuenta.
Exige remanente positivo, ausencia de peticiones pendientes 224 y 225,
y contador detenido. El vector 225 no tiene ruta de entrega de exito.
La [puerta](../INVOKE.md#perfil-aislado-de-plataforma) entrega una unica
cancelacion y deniega el token anterior antes de aceptar el nuevo WAIT.

Cada espera usa STI, HLT y CLI contiguos. El vector 224 entra por IST3.
Se comprueban el marco CPL0, RIP justo tras HLT, IF, ISR y vencimiento
antes del EOI. Se borra IF en el marco de vuelta. Se admiten hasta ocho
despertares espurios por disparo. Si la IRQ se recibe antes de 357956
ticks PM, el BSP vuelve a dormir por la fraccion pendiente. Conserva
el instante original y permite cuatro rearmes con progreso estricto.
Desde la segunda correccion se suma un milisegundo nominal al intervalo
restante si el primer ajuste no basto. El reloj PM determina cuando
se puede entregar el evento. Por encima de 447443 ticks PM o sin progreso se detiene el ensayo.
Solo se entrega un evento aunque hagan falta varias IRQ. Los 125 ms
son un umbral de rechazo de este banco, sin garantia de tiempo real.

Al salir se detiene la cuenta, se restauran divisor, LVT, SVR y LINT0
si era ExtINT, y se retira el mapeo. No se reanuda la cuenta previa
del firmware. No se programa PIC, PIT ni IOAPIC. El segundo procesador
anunciado en dual no ejecuta el kernel.

### Rescate de una IRQ perdida

El [comparador 2](../../kernel/platform/watch.inc) requiere una unica tabla
HPET de 56 B, GAS de memoria en 0xfed00000 y la configuracion de
[HPET de QEMU](https://github.com/qemu/qemu/blob/master/hw/timer/hpet.c)
con tres comparadores, contador de 64 bits, periodo de 10 ns y
`-global hpet.msi=on`. Solo BSP con APIC ID 0. El comparador debe estar
libre, en modo de 64 bits y admitir FSB. Se rechaza el modo legado.
Se conserva su configuracion, ruta, comparacion y control global. El
contador puede avanzar. No se restablece el tiempo anterior.

Cada muestra arma el vector 208 para 180 ms. Si llega, la muestra se
descarta y se admite un unico reintento con el APIC. Para WAIT se fija
un limite de respaldo a 110 ms sin extenderlo en los rearmes. El vector
208 entra por IST3, exige ISR, alarma viva y contador vencido. Ambas
rutas desarman las fuentes y comprueban que no haya solicitudes tardias
antes de procesar la muestra o el plazo. Solo el reloj PM acredita el
evento. Se retiran ambas ventanas al cerrar el reloj.

**Limite de reposo.** HPET aporta un segundo temporizador. Los dos
vectores dependen del mismo APIC para llegar al BSP. Si se pierde tambien
la entrega MSI o falla el controlador comun, HLT puede seguir dormido.
El limite externo de cinco segundos de QEMU no protege al equipo fisico.
QMP distingue el reposo con IF=1 de la parada terminal con IF=0.

### Coste y verificacion

- 6469 B NASM en dos paginas RX. La primera contiene 3847 B criticos
  y deja 249 B. Incluye el planificador de 811 B, la entrada de 239 B,
  las transiciones de privilegio y 461 B para la espera con B2.
  La segunda contiene 1049 B de tablas ACPI, 487 B de respaldo, 440 B
  de preparacion y cierre MMIO y 646 B de calibracion, reposo y cancelacion.
  El [manifiesto](../../kernel/manifest.json) fija los intervalos. El
  [verificador](../../tools/platform/platform_contract.py) coteja dos enlaces,
  dependencias, siete segmentos, las 256 puertas IDT, instrucciones,
  destinos, escrituras, sitios especiales, controles y huellas.
- Datos de Ring 0 al limite de 56 KiB. Una pagina de estado, tres pilas,
  ocho tablas, IDT y copia MADT. Rust ocupa 2352 B en una pagina RX y
  dos pilas privadas de una pagina. Total de 19 paginas o 76 KiB.
  Archivo de 29672 B. Las ventanas de APIC, HPET y pantalla son prestadas.
  La pantalla usa 19 paginas y 27648 B de escrituras en seis marcas.
- En c887d71 la pagina de estado ocupaba 1792 B. Se usan otros 868 B
  sin carga en el ELF. Dos marcos de 160 B, 512 B de FX para B2, 24 B
  del testigo y tres campos de 4 B. Se reutilizan los 512 B de FX de A.
  Otros 4 B guardan fase, fallo y desplazamiento de RIP durante WAIT.
  Quedan 1432 B dentro de la pagina. El enlazador y el banco rechazan
  desbordamientos. No hay paginas nuevas.
- La pila inicial usa hasta 16 B en el recorrido de tablas. A guarda
  128 B con sus registros y marco. B usa 40 B desde un desplazamiento
  de 512 B. Armar el primer turno alcanza 80 B con las dos llamadas.
  IST3 comienza a 1024 B del extremo BSP y usa hasta 176 B con el marco,
  registros y dos retornos. IST1 recibe 48 B y
  usa otros 8 B en el dibujo. FX de A usa 512 B de la pagina de estado.
- Tiempo hasta HLT incluye arranque y sondeo del anfitrion. Potencia,
  temperatura, porcentaje de CPU y latencia fisica sin medir.

El [banco](../../tools/platform/platform_bench.py) verifica 4096 entradas fisicas
cuando se alcanza la fase de clientes. Exige que el mismo ELF con una
y dos CPU anunciadas cambie el testigo Rust y la huella MADT.
Los controles negativos no se distribuyen.

| Caso | Evidencia |
|---|---|
| native y dual | KARTP, seis marcas, tres muestras, un evento, reloj parado, retorno y #PF esperado |
| busy_wait | KARTP, B2 en bucle durante WAIT, el vector 224 recupera la CPU |
| busy_lost | KARTP, mismo bucle y vector 224 enmascarado, recuperacion por 208 |
| lost_slice | KARTP, vector 226 enmascarado y respaldo reducido a 5 ms para forzar la alternancia por 208 |
| slice_limit | KARC, limite reducido a dos cambios, parada en el tercer disparo sin acreditar WAIT |
| lost_wait | KARTP, APIC enmascarado durante WAIT, rescate por 208 y un evento |
| lost_sample | KARTP, tres muestras perdidas, tres reintentos validos |
| lost_repeat | KARC, APIC enmascarado tambien al reintentar, sin frecuencia ni evento |
| no_msi | KARC, mismo ELF sin capacidad MSI, sin dormir ni conceder alarma |
| peer_kernel | KAX, lectura de la base supervisora desde B, #PF 5 |
| peer_rx | KAX, escritura en la pagina de codigo desde B, #PF 7 |
| early | KARTP, primer disparo adelantado, rearme y entrega tras el plazo |
| no_rsdp | K!, sin respuesta RSDP, CR3 anterior |
| bad_copy | K!, copia omitida, rechazo antes de publicar el mapa |
| wrong_token | KAX, armado denegado, permiso correcto intacto y cero IRQ |
| no_pm | K!, el puerto PM no coincide, sin acceso de E/S |
| zero_count | KARC, cuenta inicial cero, sin IRQ ni ventana MMIO |
| late_cancel | KARC, la alarma corta ya vencio, tres IRQ de calibracion y cero eventos |

## Siguiente prueba de plataforma

1. Contrastar en el mismo equipo el inventario y las marcas del nuevo
   ELF. El arranque fisico conservado corresponde al perfil anterior.
   Una diferencia de firmware se registra antes de ampliar el contrato.
2. Probar la perdida de ambas fuentes, cancelacion entre procesos,
   rutas NMI y fallos durante la retirada. Para IRQ
   externas faltan los rangos de pines, polaridad, disparo y reservas.
3. Antes de USB en metal validar IVRS, grupos, alias y retirada de DMA.
   Integrar IPC, reinicio con handles nuevos y pruebas de resistencia.

## Reproduccion

Desde el directorio del proyecto con las dependencias del banco y el
target Rust instalado. El primer comando requiere Windows y el perfil de
cinco tablas. La comprobacion historica requiere el commit 677ffd5 local.

```text
python -B -m tools inspect_acpi
python -B tools/checkpoint.py --whpx
python -B -m tools diagnostic build/host/uefi-XXXXXXXX
python -B -m tools check_boot A:/EFI/BMO-X2
python -B -m tools platform_bench --record
```

Sustituir el directorio de ejemplo por la primera corrida que muestra el
checkpoint. El cuarto comando verifica solo el diagnostico visual de ocho
marcas en modo de lectura. Contrasta las huellas con los informes
registrados y ejecuta nueve mutaciones en memoria. La comprobacion de
la foto conserva la revision humana original. Para renovar informes usar
`--record` en los tres primeros comandos segun corresponda. Conservar la
evidencia de cada equipo y revision por separado.

El quinto prepara unicamente el perfil positivo bajo
`build/platform-BMO-X2_R/<12 caracteres del SHA-256>/EFI/BMO-X2`.
La ruta se imprime al terminar. No instala ningun archivo en la unidad
de arranque ni cambia el firmware.
