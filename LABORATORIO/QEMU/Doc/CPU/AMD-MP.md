# AMD familia 19h. Arranque experimental de doce procesadores

## Alcance

El directorio [ryzen_5_5600x](../../kernel/cpu/amd/ryzen_5_5600x) separa
las comprobaciones del perfil integrado del ensayo MP descrito abajo.
El segundo tiene un ELF NASM independiente. Su consumidor futuro es el planificador de Ring 3. Hoy
prueba que se puede asignar trabajo independiente a todos los hilos del
perfil. No concede handles ni inicia procesos. La imagen unificada y
los diagnosticos de la unidad de arranque conservan sus bytes.

El [ensayo MASTER](MASTER-SMP.md) anade ocho rondas de trabajo y
validacion por hilo en otro ELF. Comparte la entrada MP y la validacion
de topologia con el ensayo inicial. El [mapa del perfil](../../kernel/cpu/amd/ryzen_5_5600x/README.md)
indica que piezas usa cada imagen. Ver tambien el [plan CPU y GPU](CPU-GPU.md).

## Lectura de la maquina

El propietario tiene un Ryzen 5 5600X. Dos recorridos de CPUID en el
anfitrion dieron AuthenticAMD, firma 00A20F12h, familia 19h, modelo 21h,
stepping 2. El auxiliar PowerShell restringe solo su propio proceso a
un procesador por muestra y restaura la afinidad en finally. El control
contrasta los ID con los registros habilitados de la MADT de la placa.
Ver [lecturas y ensayos](../../Reports/amd-mp.json).

| Nucleo | Identificadores APIC de sus hilos |
|---|---|
| 0 | 0 y 1 |
| 1 | 2 y 3 |
| 2 | 4 y 5 |
| 3 | 6 y 7 |
| 4 | 8 y 9 |
| 5 | 10 y 11 |

La MADT lista 0, 2, 4, 6, 8, 10 y despues 1, 3, 5, 7, 9, 11. Los pares
de la tabla proceden de la lectura por hilo de 8000001Eh. EAX contiene
el identificador extendido. EBX indica el nucleo y el numero de hilos
menos uno. ECX permite comprobar el nodo. Ver el [contraste de los
campos AMD](https://github.com/torvalds/linux/blob/master/arch/x86/kernel/cpu/topology_amd.c).
Los ID densos de 0 a 11 y la relacion entre hermanos son requisitos
del perfil medido. Otra placa puede necesitar otro contrato.

Para una carga del escritorio conviene medir primero un trabajador por
nucleo y luego comparar con los doce hilos. Los hermanos SMT comparten
recursos. El criterio sera tiempo de cuadro, percentiles de latencia y
energia bajo la misma carga. El reparto de esta sonda no compara esos
rendimientos ni ajusta frecuencia o limites electricos.

## Perfil integrado parked

La [entrada de Limine](../../kernel/boot/ryzen_5_5600x.conf) muestra
`BMO-X2_R - Ryzen 5 5600X - Q35 BSP` durante dos segundos en la ESP
virtual. Ver la [captura de QEMU](../../Reports/ryzen-5-5600x-q35.png).
El nombre sirve para distinguir imagenes. La firma coincide
con la CPU medida pero puede compartirse con otros modelos. No certifica
un SKU, el cableado de la placa ni los pares SMT del equipo real.

1. [La entrada](../../kernel/entry/q35.inc) comprueba la firma en CPUID.1
   y las capacidades comunes. [El inventario](../../kernel/input/acpi.inc)
   utiliza [parked.inc](../../kernel/cpu/amd/ryzen_5_5600x/topology/parked.inc)
   para contrastar AuthenticAMD y recoger los LAPIC. Usa R8D como
   mascara temporal, sin reservar memoria. La MADT puede enumerarlos
   en cualquier orden. Los registros deshabilitados con flags cero
   pueden repetir un ID. Los habilitados deben cubrir exactamente
   0..11 una vez cada uno. Quedan fuera x2APIC y altas en caliente.
2. La imagen conserva las cinco peticiones del perfil unificado sin MP.
   El cargador y el firmware deben dejar los AP inactivos. El BSP 0
   conserva la unica pila de servicio y el reloj. Se confia en la
   entrega del firmware. El kernel no vigila ni detiene otros AP.
3. [El banco](../../tools/amd/parked_bench.py) verifica los doce indices
   y la geometria 6 por 2 por QMP. Antes y despues de los casos de
   servicios comprueba en cada AP HLT, CPL0, IF=0 y que no cambien
   RIP, RSP y CR3. Son muestras, no un historial de ejecucion.
   El aviso de TCG sobre SMT impide inferir rendimiento de Zen 3.
4. [Los 32 casos](../../Reports/parked.json) incluyen 1024 ciclos de
   teclado y raton, IPC, cancelacion, recuperacion y rechazos de firma,
   fabricante, once o trece CPU, duplicado, flags y falta de SYSCALL.
   Los dos controles de lectura alteran instrucciones en una copia del
   ELF. Tras rechazo temprano se contrasta que no haya actividad AMD-Vi.

| Recurso | unified | parked |
|---|---:|---:|
| NASM enlazado | 8164 B | 8189 B |
| Datos del puente Q35 | 68 KiB | 68 KiB |
| Driver y lector Rust | 6440 + 2208 B | 6440 + 2208 B |
| Reserva total del ELF | 120 KiB | 120 KiB |

Verde en QEMU para el contrato comprobado con dos enlaces y 48 mutaciones.
Amarillo para rendimiento. El banco persistente registro 2027 IRQ,
6.125 s de CPU del emulador en 14.9635 s de carga y 0.0156 s de CPU en
0.219 s de reposo. Hubo otras pruebas en paralelo en el anfitrion.
Vatios y temperatura sin sensor atribuido. Rojo para SMP
de servicios, instalacion en el Ryzen y cesion de USB B. Falta comprobar
la entrega del firmware en metal, el grupo PCI, la cobertura de las DTE,
el drenaje y las interrupciones. El [cierre v1](../../Reports/closure.json)
mantiene separado el rechazo de la imagen original con doce CPU.

Ejecutar `python -B -m tools parked_bench` desde la raiz. La ESP se
genera en `build/host/parked-*/persistent/esp`. Usar `--review` para
reconstruir y cotejar sin arrancar QEMU. Solo `--record` sustituye el
informe del proyecto. El EFI de la unidad fisica queda fuera del banco.

## Contrato de arranque del ensayo MP

Se usa [MP de Limine](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md#mp-feature).
El cargador entrega los AP aparcados y un directorio prestado de
punteros validos. Este ensayo confia en esas paginas y conserva su mapa
durante toda la prueba. No protege contra un cargador hostil. Revision,
recuento, alineacion, extremos, modo xAPIC, presencia del BSP y unicidad
de los ID se comprueban antes del primer envio.

1. El BSP usa la pila inicial y organiza el directorio por LAPIC. La
   direccion del descriptor debe coincidir al entrar cada CPU. RDI es
   el argumento de entrega. El BSP no escribe en su propio goto_address.
2. Cada procesador adopta su pagina antes de consultar CPUID. El perfil
   requiere firma de familia y modelo, APIC coincidente y dos hilos
   por nucleo. Para la hoja AMD se exige TopologyExtensions, seis
   nucleos identificables y un solo nodo. Si la hoja existe pero su
   contenido contradice al perfil se detiene la prueba.
3. La compilacion de QEMU TCG probada no expone TopologyExtensions. El
   emulador avisa sobre SMT para el modelo AMD sintetico. Solo en
   presencia de hipervisor se admite la alternativa CPUID 0Bh, niveles
   0 y 1, verificando tipo, recuento, desplazamiento e ID completo. Se
   marca el origen 0B0000h. QMP comprueba la geometria y los 12 hilos
   del emulador. La rama AMD nativa aun no se ha ejecutado en metal.
4. Tras validar el BSP, una escritura alineada de 64 bits a cada
   goto_address publica la entrada comun. El BSP inicializa el
   directorio antes de publicar. En memoria normal WB de x86 se
   conserva el orden de escrituras. El prestamo no se revoca ni se
   reasigna. Ninguna CPU escribe el resultado de otra.
5. Cada hilo suma 4096 enteros de una progresion de paso 12, empezando
   por su LAPIC. La union cubre [0,49152). El maximo parcial 100683776
   cabe en 32 bits. Se publica el indicador de 32 bits al final de cada
   registro alineado. El BSP espera como maximo 1048576 iteraciones
   PAUSE en total. Es una cota de sondeo de arranque, sin garantia en
   milisegundos. Si falla no reutiliza el estado de las otras CPU.
6. Todas las entradas mantienen IF y DF a cero. GPR y flags volatiles,
   sin CALL, sin retorno, sin red zone y sin escritura de pila. R8D y R9
   conservan el LAPIC y su pagina durante el trabajo. Al terminar se
   ejecuta HLT. El monitor valida RIP, RSP, CPL, flags y suma por CPU en
   los casos completos. El perfil no instala IDT ni mapas privados.
   Los fallos inesperados y NMI no tienen recuperacion propia.

| Marca de depuracion | Resultado |
|---|---|
| S | Doce resultados correctos |
| N | Entrega incompatible o identificador repetido |
| C | CPUID del BSP rechazado antes de enviar |
| T | Falta un resultado al agotar la cota |
| E | Suma incorrecta |

## Coste y evidencia

| Modulo o recurso | Coste | Utilidad y control |
|---|---:|---|
| boot.asm | 219 B | Directorio y BSP. Rechaza duplicado |
| topology.inc | 355 B | Comprobacion por hilo. Rechaza 12 nucleos sin SMT |
| work.inc | 151 B | Envio y suma. Rechaza envio omitido y resultado incorrecto |
| RX total | 725 B | Todo critico. ELF 8848 B |
| Datos | 56 KiB | Una pagina de estado, una de arranque y doce de trabajo |
| Reserva ELF | 60 KiB | Incluye la pagina RX. Excluye memoria del cargador |

Los primeros 32 B de cada pagina de trabajo contienen el resultado y
el RSP observado. Quedan 4064 B por hilo sin guarda. Solo es admisible
en este ensayo sin llamadas, sin IRQ y sin CPL3. No hay estado de
servicio, TSS, proteccion por proceso ni protocolo de TLB entre CPU.

- Verde en host para las muestras y en QEMU para los 11 casos, incluidos
  dos arranques correctos y seis mutaciones adicionales del ELF. Ejecutar
  `python -B -m tools amd_bench` en el anfitrion de referencia. Usar
  `--review` para cotejar el informe sin volver a medir el equipo.
- Amarillo para rendimiento. El proceso QEMU consumio 5.0469 y 4.9688 s
  de CPU incluyendo firmware. No se midieron vatios, temperatura ni
  rendimiento del kernel en la placa.
- Rojo para instalar este ensayo, habilitar SMP en el perfil integrado o
  presentar sus resultados como evidencia del escritorio. Primero hay que
  separar los recursos de excepcion, sincronizar revocaciones e invalidar
  traducciones en todos los procesadores antes de reciclar un marco.
