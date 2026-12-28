# Entrada USB e IPC en el mismo arranque

Estado `qemu`. [Informe](../../Reports/input.json), [contrato](../../kernel/manifest.json)
bajo `input_pair` y [sitios y dependencias](../../kernel/input/sites.json).
En Q35 un BSP ejecuta el [inventario ACPI y PCI](../Metal/INVENTARIO-ACPI.md)
antes de cambiar CR3. El mismo ELF descubre xAPIC, HPET, AMD-Vi y
xHCI, verifica la linea INTx y ejecuta el planificador con USB e IPC.
La sonda de [plataforma](../Arquitectura/PLATAFORMA.md) se conserva como regresion.
El ensayo usa discos virtuales. La [variante unificada](../Arquitectura/UNIFICADO.md)
mantiene el protocolo de entrada del puente y convierte al lector en
gestor de dos trabajadores, cada uno con pila y prestamo distintos.

## Separacion y coste

| Marcos desde la imagen | Propiedad y acceso |
|---|---|
| 0 | NASM supervisor RX. 3983 B de entrada, proteccion y cambios de contexto |
| 1 a 11 | Estado, tres pilas de kernel y siete tablas. 44 KiB |
| 12 y 14 | Driver Rust RX en 0x403000 y 0x404000. 6440 B |
| 13 | Pila del driver RW/NX, VA 0x402000 |
| 15 | Cola AMD-Vi RW/NX. El inventario escribe el RID en la primera orden |
| 16 y 17 | DTE y PT de E/S. Junto a la cola suman 12 KiB |
| 18 | DMA RW/NX de la primera instancia. Cuarentena tras retirada |
| 19 y 20 | Consumidor Rust RX de 1032 B en 0x400000 y pila privada RW/NX en 0x402000 |
| 21 | DMA RW/NX de reserva para una sola instancia nueva |
| 22 | NASM supervisor RX. 3917 B de inventario, reloj, IRQ, recuperacion y contabilidad IPC |

La reserva total es de 23 paginas o 92 KiB. Se cobran 56 KiB de datos
a Ring 0 y 28 KiB a Ring 3, incluidos los dos buffers DMA. Las dos paginas RX del
kernel suman 7900 B de codigo. Quedan 113 B en la pagina critica
y 179 B en la auxiliar.
En los 96 B antes de la TSS caben el registro IPC de 82 B, 6 B de
alineacion y el recibo de AMD-Vi de 8 B. El estado alcanza
4048 B, con 944 B para limites y mapas de retorno. Quedan 48 B al
final de la pagina. Se conserva la reserva previa de RAM.
Las ventanas MMIO de supervisor y usuario no son RAM privada.

### Excepcion para un puerto Q35

El [perfil de puente](../Metal/INVENTARIO-ACPI.md#grupo-exclusivo-en-q35) tiene
[contrato separado](../../kernel/input/bridge-sites.json) bajo input_bridge
e [informe propio](../../Reports/input-bridge.json). Reserva 26 paginas,
104 KiB en total. Cambian solo los marcos a partir de 16. Las cuatro
paginas de DTE desplazan tres posiciones todos los marcos desde la PT
de E/S hasta la segunda pagina RX. Ring 0 usa 68 KiB de datos. El
selector y la ventana del puerto consumen 8 B al final del estado,
con 40 B libres. El mapa de retornos conserva sus 944 B.

El codigo suma 8169 B. De los 269 B adicionales, 111 corresponden al
recorrido PCI, 66 al contraste IVRS y 92 a la ruta del puerto. Esta
ultima cabe en la pagina critica, que pasa a 4075 B. La auxiliar usa
4094 B. Quedan 21 y 2 B respectivamente. El ABI y los dos clientes
Rust son identicos. La excepcion se selecciona al construir el ELF.

### Coste de la compactacion

Comparacion del ELF integrado con c42ab83. Solo se muestran los
modulos que cambiaron de tamano. La prueba compara bytes enlazados.

| Modulo | Antes | Ahora | Diferencia en B |
|---|---:|---:|---:|
| domain_map | 636 | 610 | -26 |
| pair_gate | 640 | 621 | -19 |
| clear_client | 819 | 783 | -36 |
| clock_open | 636 | 603 | -33 |
| sleep_input | 688 | 619 | -69 |
| inventory | 940 | 821 | -119 |
| find_usb | 219 | 247 | +28 |
| check_ivrs | 339 | 321 | -18 |
| _start | 247 | 297 | +50 |
| wake_fault | 144 | 107 | -37 |
| reset_only | 275 | 330 | +55 |
| Total del kernel | 8124 | 7900 | -224 |

Las comprobaciones cercanas comparten un salto al cierre que ya
correspondia a cada error. El [verificador](../../tools/input/input_contract.py)
coteja los destinos finales de esos saltos. Al retirar USB, CLD y
REP STOSQ limpian las entradas 3 a 8 de la PT de usuario con IF=0.
En el canal se borran tx, rx, control y buzon, cuatro qwords contiguos.
El contador sent queda fuera. Se comprueban en el ELF el origen,
los limites y el orden de los campos. Los controles alteran el numero
de escrituras, los saltos y las comparaciones PCI. Las trazas y los
diarios verifican la recuperacion tras las dos retiradas.

### CPU admitida y camino a SMP

El [punto de entrada](../../kernel/entry/q35.inc) supone el modo largo
entregado por Limine. Antes del primer RDMSR comprueba CPUID. En la
hoja 1 exige los bits EDX 0, 5, 6, 9, 16, 23, 24, 25 y 26. Cubren FPU,
MSR, PAE, APIC, PAT, MMX, FXSR, SSE y SSE2. En 80000001h exige los bits
11, 20 y 29 para SYSCALL, NX y modo largo. NOT y TEST detectan un bit
ausente. Se retiran las comprobaciones duplicadas de wake_fault. Coste
neto de 13 B una vez por arranque. No se usa el fabricante para admitir.

El perfil necesita ademas WP, NXE, paginacion de cuatro niveles, un BSP
xAPIC y las tablas y dispositivos del [inventario](../Metal/INVENTARIO-ACPI.md).
Las sondas Nehalem y Phenom con una vCPU usan el mismo xHCI y AMD-Vi
emulados en Q35. Se desactiva fxsr-opt en Phenom. El monitor coteja
fabricante y modelo virtuales, numero de CPU y bits MMX y SYSCALL.
Sin MMX o sin SYSCALL se obtiene K!. Con dos CPU se obtiene KA! al leer
MADT. Las tres rutas paran sin programar AMD-Vi. Ninguna demuestra VT-d.

Para SMP crear un perfil independiente. El [manual de Intel, volumen 3A](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html)
describe el arranque de procesadores secundarios. Antes de compartir
trabajo exigir identificadores unicos, arranque con confirmacion y
plazo, pilas, TSS, IST, estado FX, temporizador y contexto por CPU.
La PT unica actual se reescribe al cambiar de proceso. Probar separacion
de mapas y retirada de traducciones en todas las CPU antes de reutilizar
memoria. Verificar que un WAIT no pueda completarse dos veces por IRQ,
cancelacion o vencimiento concurrentes. Medir RAM por CPU y probar al
menos dos y cuatro vCPU, incluida una que no confirme el arranque.

### Contextos y pilas

La [puerta](../../kernel/input/gate.inc) usa dos zonas disjuntas de la pila
BSP. SYSCALL usa 128 B y la preempcion 160 B en la misma zona. La
segunda comienza 512 B por debajo del extremo. IST3 parte a 1024 B y
usa hasta 160 B. Los fallos de usuario disponen de RSP0 a 1536 B e IST1
para #PF. IST2 queda reservada para #DF. Solo se habilita el conjunto
x87/MMX/SSE2. Cada proceso tiene un area FX de 512 B.

El [relevo](../../kernel/input/transfer.inc) ocurre en el BSP con IF y DF
a cero. Guarda las seis hojas de codigo, DMA y BAR del driver, las limpia,
cambia codigo y pila, recarga CR3 y restaura FX. La PT de usuario solo
tiene un escritor supervisor. El consumidor no ve el driver ni su memoria
de trabajo. No hay asignaciones por evento. Los formatos HID viven en
[Rust](../../ring3/input/reader.rs).

## Contrato cerrado de la sonda

| Llamada | Entrada y resultado |
|---|---|
| INVOKE, RAX=1 | RDI=tx, RSI=1, RDX=palabra de 64 bits. Devuelve 0 al aceptar, -4 con buzon lleno o -7 al agotar la cuota |
| WAIT, RAX=0 | RDI=rx, RSI=0 consulta o 1 espera. RDX=0 al entrar. Devuelve la palabra solo en exito |
| WAIT, RAX=0 | RDI=tx, RSI=0 consulta espacio o 1 espera hasta 50 ms si hay palabra. Si hay relevo pendiente, 1 tambien permite completarlo. RDX=0 |
| WAIT, RAX=0 | RDI=dispositivo, RSI=RDX=0. Dormir con la IRQ de xHCI, xAPIC y respaldo HPET |
| WAIT, RAX=0 | RDI=control, RSI=2, RDX=0. Devuelve la epoca activa en RDX o -4 si no existe |
| INVOKE, RAX=1 | RDI=control, RSI=2, RDX=epoca. Solo cancela el WAIT del lector de su propio canal |
| INVOKE, RAX=1 | RDI=0x20007, RSI=3, RDX=0. Confirmar reset una vez, solo durante la recuperacion |

Para la generacion g los tokens valen `(g << 16) | indice`. El emisor
tiene los indices 3, 4 y 6 (dispositivo, tx y control), el receptor solo el 5. Se compara el token
completo en el contexto activo. El cliente no proporciona direcciones de
retorno ni identificadores de proceso como autoridad. Una palabra de igual
valor que el token USB se entrega sin transferir derechos. Los errores
limpian RDX. -1 selector, -2 permiso o cierre, -3 argumentos, -4 ocupado
o vacio, -5 plazo vencido, -6 cancelacion externa y -7 cuota de envio
agotada. El registro de presencia es independiente
del valor. La prueba transporta cero y todos los bits a uno.

## Dos esperas y cuotas

El [modulo de cola](../../kernel/input/queue.inc) recibe el control
despues de las comprobaciones de identidad, handle, operacion y datos
en la puerta. El BSP modifica la cola con IF=0 y sin pila adicional.
Dos registros independientes cubren el unico canal del perfil.

| Extremo | Alta | Resolucion |
|---|---|---|
| rx | WAIT con buzon vacio. Epoca y plazo HPET de 50 ms | Entrega, plazo, cancelacion externa o retirada |
| tx | WAIT de espacio con buzon lleno. Plazo HPET propio de 50 ms | Consumo antes del limite, vencimiento o retirada |

Cuando el driver publica y pide espacio antes de despachar al lector,
ambas esperas coexisten. El contador `overlap` lo registra antes del
relevo. No se asignan colas por proceso. El bit de presencia distingue
el valor cero de un buzon vacio. La consulta sin bloqueo no arma plazo.

Se comprueba el plazo tx inmediatamente antes de consumir. La igualdad
vence aunque el lector pueda tomar la palabra en ese instante. Si el
lector sigue ejecutando sin consumir, el primer turno que detecta el
vencimiento guarda su marco y devuelve -5 al emisor. El resultado se
fija una vez. El plazo determina el resultado y la entrega depende del
siguiente relevo. Rust intenta WAIT hasta ocho veces por palabra aceptada.
Nunca repite SEND por un vencimiento. Un fallo del lector cancela la
espera pendiente y retira la sesion completa.

Cada instancia admite hasta 64 envios entre despertares del dispositivo.
Cada SEND aceptado cuesta un credito. Lleno tiene prioridad sobre cuota.
Un rechazo conserva buzon y creditos. Consultas, errores, entregas, IRQ
espurias y cambios de contexto no recargan el saldo. Un despertar real
de WAIT del dispositivo por IRQ o reloj lo repone a 64. El driver puede
dormir y reintentar una vez un envio rechazado por cuota. Es un limite
por tanda, sin garantia de tasa por segundo. La cuota del lector es
una espera activa y 16 turnos hasta bloquearse. La de CPU del driver
sigue siendo independiente del credito de envio.

En reposo o tras cierre se exige que `space_waits` sea la suma de
`space_ok`, `space_late` y `space_cancel`, y que `sent` sea igual a
`received + discarded`. El cierre terminal cuenta por separado en
`rx_abort` las esperas rx que quedan sin contexto para devolverlas.
El monitor comprueba tambien saldo, buzon, marco pendiente y plazos.

## Cancelacion entre procesos

El lector arma una espera de 50 ms en el contador HPET de 100 MHz. Cada
registro incrementa una epoca de 64 bits y agotar el contador detiene el
perfil. El emisor necesita el permiso de control vigente, independiente
de tx. La epoca se conserva al cambiar de generacion. Bajo IF=0 en un
solo BSP, el kernel resuelve la solicitud en este orden.

| Condicion | Resultado |
|---|---|
| Extremo ajeno, instancia retirada, espera ausente o epoca obsoleta | -2 sin tocar al lector. Una epoca cero es argumento invalido (-3) |
| Palabra en buzon | -4. El mensaje se conserva para la via de recepcion |
| Tiempo igual o posterior al plazo | Ambos reciben -5. El plazo se cuenta una vez |
| Antes del plazo | Se compromete la cancelacion. El lector recibe -6 y el emisor recibe 0 cuando el lector vuelve a esperar |

El retiro del canal devuelve -2 al lector por una via separada. Un
mensaje tardio permanece en el buzon para el siguiente intento. El
nuevo WAIT lleva otra epoca. Las alarmas del sistema siguen activas al
cancelar una espera individual. La prueba contrasta en reposo que las
epocas creadas coincidan con las entregas a lectores dormidos, los
vencimientos, las cancelaciones externas, los cierres y la espera activa.

## Preempcion y reposo

El [reloj](../../kernel/input/clock.inc) normaliza CS y SS, comprueba
IA32_APIC_BASE y PAT, y toma la mediana de tres muestras HPET de al menos
12,5 ms. Programa el xAPIC periodico con divisor 16 para un turno nominal
de 6,25 ms. El vector 49 marca turnos. El comparador 2 del HPET entrega
MSI al vector 48 cada 25 ms y rescata el turno si han pasado al menos
12,5 ms desde el ultimo. Ambos dependen de poder entregar una IRQ al BSP.
Falta cobertura si se pierden los dos. El PIT permanece enmascarado.
El PIC entrega la linea validada por ExtINT solo en WAIT. El vector 63 es espurio
del APIC. En CPL0 solo se habilita IF en los dos STI, HLT, CLI verificados.

El [planificador](../../kernel/input/schedule.inc) cede al lector si tiene
un marco suspendido, una palabra para su espera o un plazo vencido. El
lector puede ceder por IRQ al driver interrumpido. Nunca se despacha un
proceso que sigue bloqueado. El temporizador comprueba RIP contra los
inicios de instruccion reconstruidos con Capstone. IST3 guarda quince
registros y cinco campos de IRETQ. Los copia a la zona del dueno antes
de reutilizar IST3. Se alternan PT, CR3 y FX. Los presupuestos de
512 interrupciones de turno para el driver y 16 para el lector se
renuevan al dormir en el dispositivo o registrar WAIT del lector,
respectivamente. Son cotas de turnos observados, no de tiempo de pared.
Ambos extremos comparten un unico reinicio. Un bloqueo anterior al
primer WAIT del lector agota su cuota sin poder renovar ese lector.

Los [vectores espurios del PIC](https://wiki.osdev.org/8259_PIC#Spurious_IRQs)
39 y 47 se verifican contra ISR. Para el segundo se reconoce la cascada
en el maestro. No se acreditan como entrada.

## Confirmacion de AMD-Vi

El [perfil integrado](../../kernel/memory/domain.inc) condiciona cada
cambio de dominio a una escritura de AMD-Vi. En [QEMU](https://github.com/qemu/qemu/blob/master/hw/i386/amd_iommu.c)
la orden Completion Wait con Store escribe su dato en memoria del
invitado. El [inventario](../../kernel/input/pci.inc) completa una vez
los cuatro destinos fisicos antes del cambio de CR3. Apuntan al mismo
qword alineado de la pagina supervisora de estado, desplazamiento 504.
El BSP arranca con ese campo en cero. El controlador xHCI solo recibe
la IOVA 0x1000 de su buffer. La direccion del recibo queda fuera del
mapa de usuario y de esa traduccion.

| Lote | Orden anterior a Completion Wait | Recibo | Accion condicionada |
|---|---|---:|---|
| Alta | Invalidar DTE del RID descubierto | 32 | Habilitar el primer cliente USB |
| Retirada | Invalidar IOVA tras borrar la hoja | 64 | Admitir limpieza y posible reset restringido |
| Reapertura | Invalidar IOVA con la hoja de reserva | 96 | Emitir permisos de segunda generacion |
| Baja final | Invalidar IOVA tras retirar la reserva | 128 | Concluir sin tercera generacion |

Cada lote ocupa 32 B en la misma pagina de cola. La cola usa 128 B
en vez de 64 B. No hay vuelta al inicio. La espera con IF=0 compara
el valor exacto hasta 4096 veces y usa PAUSE si aun no coincide.
Es un limite de iteraciones, sin garantia de tiempo real. Luego exige
que la cabeza coincida con el final del lote. Este coste solo aparece
al cambiar el dominio. El reposo ordinario sigue usando HLT.

Un fallo produce D y fuerza cierre 5. Se solicita desactivar bus master
y decodificacion PCI, se borra la hoja de E/S y se revocan todas las
concesiones. Z indica parada con los mapas de usuario retirados. No se
envian nuevas ordenes por la cola fallida. Ambos buffers quedan en
cuarentena hasta apagar. No se supone que eliminar la hoja haya purgado
una traduccion cacheada. La confirmacion de una orden en el emulador
tampoco acredita drenaje de transacciones en el equipo fisico.

El [monitor](../../tools/input/input_dma.py) contrasta los cuatro lotes en RAM
con el RID, la base fisica derivada de CR3, el valor final y el orden
de cola, invalidaciones, recibos y traducciones en la traza. El
[verificador](../../tools/input/input_contract.py) examina en el ELF el origen
del destino, las cotas, las ramas de cierre y la secuencia de valores.

## Retirada y recuperacion

Un solo BSP y dos generaciones. La salida cooperativa del
[driver Rust](../../ring3/input/driver.rs) detiene xHCI antes de la trampa
en 0x403008. Para la perdida del driver con xHCI activo se admite una
excepcion de cliente o agotar 512 turnos sin dormir. El cierre descarta
y cuenta la palabra que aun no se consumio. Nunca se repite una entrega
ya comprometida. Un marco de retorno invalido termina el servicio. Un fallo supervisor detiene el BSP.

| Lector al perder el driver | Accion tras revocar |
|---|---|
| Sin primer turno, sin marco y epoca cero | Entrar por la direccion inicial con registros limpios. El primer uso del handle viejo encuentra el canal cerrado |
| Suspendido en WAIT | Resolver la espera con -2 en su marco supervisor de 128 B |
| Interrumpido en CPL3 y sin WAIT | Restaurar su marco de 160 B y su estado FX. El lector termina el trabajo iniciado y observa la revocacion al volver a usar el handle |

No se inventa una espera al restaurar un marco de IRQ. En ese caso la
cuota de CPU del lector no se renueva. El permiso nuevo solo se utiliza
al rearmar la recepcion. El lector conserva su propio diario.

### Perdida del lector

[Reconstruir el par](../../kernel/input/rebuild.inc) solo si el dueno es
el lector de primera generacion, el canal esta abierto, la epoca ya
avanzo y no queda una recepcion armada. Se admite una excepcion de
cliente o agotar 16 turnos. El estado interno de cierre 4 reserva esta
ruta hasta completar la retirada. El contador de epocas se conserva.

Se descartan ambos contextos. Se borran los 4096 B de pila del lector y
sus 512 B de FX, se inicializan x87 y MXCSR y se entra con registros
generales a cero. En 0x402008 solo recibe RX 0x20005. Rust exige que el
token anterior falle y abre el diario con 0x40000 (soltar todo). Es una
marca local de cambio de sesion. No se infieren teclas desde la pila
retirada ni se promete continuidad del diario o entrega a un escritorio.
El nuevo WAIT permite iniciar el reset restringido del driver.

### Fases comunes

1. [Retirada](../../kernel/memory/domain.inc). Con IF=0 se enmascara el PIC,
   se desactiva bus master y decodificacion PCI y se retiran hojas
   de usuario e IOVA 0x1000. Se exige el [recibo y la cabeza de la
   cola](#confirmacion-de-amd-vi). Se cierran dispositivo, tx, rx y control. Si solo cae el driver, el lector
   conserva su pila, recibe -2, rechaza el token viejo y registra
   liberaciones de teclado y mouse. Su siguiente WAIT usa 0x20005.
2. [Reset restringido](../../kernel/input/reset.inc). Se limpian pila y FX.
   Antes de conceder el reset, Ring 0 comprueba el primer enlace de
   capacidades PCI en 34h, el ID PCIe 10h en A0h y Device Status en AAh.
   El [xHCI de QEMU](https://github.com/qemu/qemu/blob/master/hw/usb/hcd-xhci-pci.c)
   con MSI y MSI-X desactivados usa esa posicion. Se exige a cero el
   bit 5 de [Device Status](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux.git/+/master/include/uapi/linux/pci_regs.h)
   en una lectura de 32 bits desde A8h. Si hay transacciones pendientes
   o falta la capacidad, cerrar sin reintento. Son 55 B, tres lecturas
   y hasta 8 B temporales de pila en CALL, solo al intentar recuperar.
   Este bit no acredita la llegada de todas las escrituras al destino.
   Si las tres comprobaciones pasan, se abre la fase de reset.
   El driver recibe en 0x40200c el permiso 0x20007. Solo ve texto RX,
   pila RW/NX y la primera pagina de registros del BAR. PCI Command
   queda en 0x402, con INTx y bus master desactivados. No hay DMA,
   runtime, doorbells, tx ni control. Se mantiene al lector en WAIT
   durante un maximo de 16 turnos observados. Rust solicita parada y
   HCRST con esperas acotadas. Solo INVOKE con el permiso de reset
   puede confirmar. Ring 0 comprueba Run/Stop y HCRST a cero, HCHalted
   activo, CNR a cero y PCI Command intacto. Esto comprueba el estado
   final en QEMU, sin acreditar drenaje fisico ni la secuencia de escrituras.
3. [Reentrada](../../kernel/input/lifetime.inc). Se desecha el marco de
   SYSCALL y se limpian otra vez la pila y FX. En raiz se publica 21
   en lugar de 18 y en puente 24 en lugar de 21, se invalida y se reabre el servicio con nuevos
   handles. El marco anterior permanece aislado hasta apagar. En el segundo
   cierre del driver el consumidor libera las entradas y se termina sin tercera
   generacion. Si falla el reset, termina sin publicar la reserva.

### Controles del anfitrion

Los controles dma_pending y lost_cap sustituyen una lectura PCI en
la imagen adversa por el bit pendiente o el identificador ausente.
Se exige KFTZ, recibo 64 y una sola invalidacion de pagina. Nunca debe
aparecer Q ni R, ni otro marco, hoja o permiso. La inyeccion pertenece
al ELF de prueba. QEMU no reproduce la demora de un dispositivo fisico.

El banco localiza la funcion de retirada de Rust en el mapa de enlace.
En los controles de perdida con USB activo sustituye el inicio de esa
funcion antes del primer acceso al BAR. En los tres controles tempranos
provoca #UD durante el protocolo inicial de Rust, antes de activar USB.
La sonda de lector interrumpido acorta el trabajo del emisor y exige
que el lector compruebe R10 y XMM0 al continuar. Estos casos de perdida
conservan el NASM del kernel.

| Caso | Propiedad observada |
|---|---|
| no_receipt | Suprimir Store. La cola avanza pero el recibo sigue en cero. KDZ sin actividad xHCI |
| stale_dma | Confirmar la primera retirada con 32 en vez de 64. KFDZ sin reset |
| stale_reopen | Devolver 64 en vez de 96. KFQDZ sin servir la reserva |
| stale_final | Repetir 96 al cerrar la segunda generacion. KFQRFDZ sin tercer intento |
| renew_reader | #UD tras tecla y boton. Comprobar pila, marca de sesion, token, plazo, reset y carga con semilla 0x5845 |
| renew_stall | Mismo punto, sin ceder CPU. Exigir un agotamiento de cuota y USB activo tras el reset |
| reader_twice | Dos bajas del lector. Exigir KLQRZ, tres invalidaciones y cero hojas o permisos activos |
| bridged | Controlador detras de un puerto PCIe. QMP confirma el bus secundario y KP! sin dominio |
| mixed_bridge, empty_bridge | Un controlador en la raiz y un puente con o sin segundo xHCI. Ambos casos exigen KP! |
| other_xhci | Segundo fabricante en la raiz. Rechazar por clase y modelo antes de programar AMD-Vi |
| virgin | Perdida antes del primer envio. Entrada limpia del lector y USB en segunda generacion |
| queued | Perdida con palabra aceptada y pendiente. Un descarte y una cancelacion |
| paused | Perdida con lector interrumpido. Una restauracion, sin cancelacion ficticia ni descarte |
| quota | Tres envios de arranque y 61 adicionales. Dos rechazos -7 y entrada posterior tras dormir |
| space_equal, space_after | Inyectar igualdad y lectura posterior en la decision de consumo. Contar -5 en Rust sin repetir la palabra |
| space_tick | Solo en esta sonda reducir el plazo tx a 12,5 ms y demorar el primer consumo. Exigir desalojo por temporizador y reintento de WAIT |
| active_fault, moved_fault | #GP por CLI con tecla y boton activos. Recuperacion en dos topologias |
| active_page | #PF al intentar leer el texto del lector en 0x400000 |
| active_spin | Bucle sin cesion hasta agotar la cuota. Continuan los ticks y el lector |
| active_twice | Dos #UD con USB activo. Se agota el cupo y se cierran los permisos |
| reset_dma | #PF en 0x405000 durante reset. Marco de reserva intacto |
| reset_live | Saltar la parada y el reset. INVOKE encuentra el transporte activo y cierra |
| reset_spin | El monitor pausa en cuarentena, inspecciona las cuatro hojas y comprueba el cierre al agotar la cuota |

En la traza F indica perdida del emisor, L la del lector, Q la fase restringida, R la
reentrada y Z la retirada terminal. G marca la ruta de excepcion comun
y P la de pagina. El monitor contrasta las traducciones por segmento de
invalidacion. Compara ademas el hash del primer marco despues de la
reentrada y al terminar la carga. Esa comparacion cubre dos instantes.

## Evidencia y limites

El [revisor](../../tools/input/input_review.py) contrasta los hashes de los
ELF y reconstruye los diarios de las cuatro semillas. Probar con
`python -B -m tools input_review`. Este control usa el informe guardado.
Ejecutar `python -B -m tools input_bench` para repetir o agregar
`--record` para renovar el informe. Para la imagen de puente agregar
`--bridge` a ambos comandos. El banco compila dos veces, lee
los segmentos, las 64 puertas, instrucciones, destinos, escrituras,
recursos y huellas. Se rechazan mutaciones antes de lanzar QEMU.
Los controles adversos se generan en el anfitrion. En `persistent` cada
muestra va desde la primera inyeccion QMP hasta observar en el diario
la liberacion de la tecla o del boton. Los percentiles usan el rango
entero superior. Se excluyen el arranque y la reconexion previa. El
recuento de palabras incluye estos mensajes de control y los de carga.
Las sondas `driver_spin` y `reader_spin` verifican el cierre al vencer
el presupuesto de CPU de cada cliente.

- `preempt` y `lost_slice` introducen trabajo Rust acotado y comparan
  R10 con XMM0. Exigir relevo en ambos sentidos y entrada posterior.
  En el segundo caso el vector 49 se enmascara tras calibrar.
- `cancel_equal` y `cancel_after` sustituyen solo la lectura HPET de
  CANCEL por el plazo exacto o el maximo de 64 bits. Son controles
  deterministas del comparador. El caso normal usa el reloj sin alterar.
- `no_msi` retira la capacidad de respaldo antes del arranque.
  `bad_resume` omite el bit de la instruccion interrumpida y exige cierre
  con cero hojas de usuario, cero traducciones DMA y cero permisos.

- Verde en QEMU para los casos aprobados del informe. El monitor compara
  el diario circular del consumidor con los eventos inyectados, los
  contadores de presion y entrega, los mapas y la traza de AMD-Vi.
- Amarillo para el rendimiento de IPC aislado, multiples productores,
  cancelacion arbitraria, supervisor general de procesos, topologias
  distintas, potencia y temperatura. Los tiempos de CPU corresponden
  al proceso QEMU en el anfitrion.
- Rojo para instalar este mapa en hardware fisico. Queda contrastar
  inventario, aislamiento y retirada en el equipo de destino.
