# Servicios con memoria revocable en Q35

Estado `qemu`. [Informe](../../Reports/services.json) y
[contrato enlazado](../../tools/services/services_contract.py). El consumidor es un
[gestor Rust](../../ring3/services/manager.rs) que necesita sustituir un
[trabajador](../../ring3/services/worker.rs) sin perder el progreso del otro.
La sesion admite un gestor y dos trabajadores vivos en un solo BSP. Ambos
trabajadores ejecutan la misma plantilla RX medida. El gestor decide cuando
pedir altas, enviar, esperar y retirar. El kernel controla autoridad,
memoria, cambio de contexto, excepciones y tiempo.

- Verde para los 17 casos en QEMU, incluidos 64 ciclos de reutilizacion
  al final de la sesion normal. Dos canales, una palabra por canal.
- Amarillo para cargas de larga duracion, energia y coste por operacion.
  La fabrica ensaya una imagen fija. Cargar paquetes y elegir politicas de
  reinicio generales son tareas futuras de Ring 3.
- Rojo para usar este ELF en metal o deducir que retira DMA. El inventario
  exige ACPI con IVRS y los relojes Q35. No programa AMD-Vi ni xHCI.
  Los [perfiles USB](../Dispositivos/ENTRADA-IPC.md) tienen sus propias pruebas.

La [integracion con USB](../Arquitectura/UNIFICADO.md) tiene evidencia propia. Usa
entrega directa y pares de marcos reservados desde el enlace.

## Coste

| Reserva o medida | Coste | Utilidad |
|---|---:|---|
| RX critica | 3048 B | Entrada, tablas, cambios de contexto, ABI, IRQ y retirada |
| RX auxiliar | 1725 B | Calibracion, inventario y eleccion de marcos |
| RX total | 4773 de 8192 B | 3419 B de margen, incluidos 1048 B criticos |
| Datos de Ring 0 | 48 de 56 KiB | Estado, tres pilas, siete tablas CPU e IDT |
| Estado en la primera pagina de datos | 3088 B | Incluye cuatro areas FX de 512 B. Quedan 1008 B |
| Ring 3 | 28 KiB | Gestor de 1341 B, trabajador de 472 B, tres pilas y dos prestamos |
| RAM total de la imagen y el grupo de marcos | 84 KiB | 12 paginas de datos, dos RX y siete de usuario |
| ELF en disco | 31192 B | Incluye entregas Rust y alineacion |

La corrida normal del informe midio 5.0312 s de CPU acumulada del proceso
QEMU durante 4.485 s de reloj del anfitrion hasta la captura. Incluye
firmware, emulacion y varios hilos. No permite atribuir consumo al kernel.
Vatios, julios y temperatura sin medir. La RAM anterior excluye firmware,
cargador, ventanas MMIO y memoria del emulador. Los dos clientes usan
`x86_64-unknown-none`. Ring 0 se ensambla exclusivamente con NASM.

## Marcos

El [mapa](../../kernel/services/map.inc) parte de la lista de Limine que
valida [inventario](../../kernel/input/acpi.inc). Entre 1 y 1024 descriptores
ordenados, sin solape ni desbordamiento. Elegir las primeras cuatro paginas
de la ultima region admisible de tipo 0 con base alineada desde 1 MiB,
fin antes de HPET o en su base y sin tocar las 17 paginas de la imagen
ni la raiz CR3 previa. Sin region util, detener antes de publicar. La
reserva dura toda la sesion. La baja devuelve dos marcos a la fabrica.
No hay asignador de RAM general.

El [enlace](../../kernel/services/boot.ld) entrega cinco segmentos. Pagina
0 RX, 1 a 11 RW/NX, 12 a 14 R/NX para las cargas de usuario, 15 R/NX
para la IDT y 16 RX auxiliar. Tras publicar CR3, las ventanas supervisoras
13 y 14 son xAPIC y HPET UC/NX. Las 17 a 20 dan acceso RW/NX supervisor
a los cuatro marcos elegidos. Las direcciones de reloj se contrastan con
0xfee00000 y 0xfed00000. No trasladar este mapa a otra plataforma.

| VA de usuario | Gestor | Trabajador activo |
|---|---|---|
| 0x400000 | RX del gestor | RX de la plantilla |
| 0x401000 y 0x403000 | Guardas | Guardas |
| 0x402000 | Pila propia RW/NX | Pila privada del slot RW/NX |
| 0x404000 | Prestamo 0 RW/NX si existe | Solo su prestamo R/NX |
| 0x405000 | Prestamo 1 RW/NX si existe | Ausente |

Un par de marcos por slot, primero pila y luego prestamo. Cada relevo
reconstruye la PT activa con IF=0 y recarga CR3. No hay PCID, paginas
globales ni ejecucion simultanea de dos clientes. El escritor permanece
suspendido mientras el trabajador lee. El modelo no se extiende a SMP.

## Puerta

RAX selecciona WAIT (0) o INVOKE (1). RDI lleva el handle completo,
RSI la operacion y RDX el dato. Al volver RAX contiene el estado y RDX
el resultado, cero en errores. El token por si solo carece de autoridad.
Se resuelve con la tabla supervisora y el contexto activo. El trabajador
no recibe la fabrica ni puede usar el canal de su vecino.

| Handle y operacion | Condicion y efecto |
|---|---|
| Fabrica 0x10003, INVOKE 1 | Gestor, dato cero. Crear una instancia y devolver su canal |
| Fabrica, INVOKE 2 | Dato cero, ambos slots libres. Cerrar la sesion |
| Canal, INVOKE 1 | Enviar una palabra de 64 bits. Con buzon lleno conservar el dato anterior |
| Canal, WAIT 0 | Dato cero y palabra pendiente. Ceder al trabajador y recibir su respuesta |
| Canal, INVOKE 2 | Dato cero. Revocar, contabilizar un posible descarte y limpiar |
| Respuesta, INVOKE 1 | Solo trabajador activo con peticion pendiente. Contestar y quedar suspendido |

Al primer turno RDI contiene el permiso de respuesta y RSI la palabra.
Al siguiente, el retorno de la respuesta anterior entrega el dato en RDX.
La generacion ocupa los bits 16 a 31. El indice bajo es 0x10 + slot para
el canal y 0x20 + slot para la respuesta. El slot se retira tras agotar
65535 generaciones. La fabrica no delega ni acepta direcciones.

Errores locales de este perfil. -1 selector desconocido, -2 permiso
denegado, -3 argumento u operacion invalida, -4 ocupado o sin trabajo,
-5 plazo del trabajador y -6 perdida del contexto. El plazo del turno
es 50 ms. Se comprueba por IRQ y al entrar por SYSCALL. El reloj xAPIC
usa intervalos nominales de 6.25 ms con respaldo HPET de 25 ms. La sesion
de prueba tiene un limite de 5 s. El instante de deteccion depende de la
entrega de IRQ. No se garantiza tiempo real.

## Relevo y retirada

[SYSCALL](../../kernel/services/gate.inc) admite la continuacion 0x400005 y
RSP entre 0x402400 y 0x402ff0. FMASK retira IF y DF. Desde el extremo
superior de la pila supervisora los tres marcos de 128 B crecen hacia
abajo a partir de los desplazamientos 0, -512 y -1024. RSP0 usa -1536
e IST3 usa -2048. #PF usa IST1 y #DF usa IST2. La entrada de CPL3 limpia
registros y restaura FX inicial. [El relevo](../../kernel/services/switch.inc)
conserva los registros guardados y FX de cada contexto. El banco cruza
R10 y XMM15 con un patron por instancia y peticion.

[La baja](../../kernel/services/recover.inc) descarta el marco del trabajador
y conserva su generacion. Con DF=0 borra siete palabras de 64 bits del
slot y seis entradas de la PT, recarga CR3 y borra 1024 palabras de pila
y prestamo y 64 de FX. El gestor recupera solo sus vistas vigentes.
Si el gestor falla o deja de cooperar se retiran ambas concesiones,
las hojas de usuario, el grupo de cuatro marcos y las tres copias FX.
La pila privada del gestor permanece como diario del banco tras el cierre,
sin mapeo de usuario. Nunca reutilizarla sin limpiar.

## Evidencia reproducible

Desde la raiz con las dependencias del proyecto disponibles en el entorno.

```powershell
python -B -m tools services_bench
python -B -m tools services_bench --review
python -B tools/review_ring0.py
```

El primer comando compila dos veces y ejecuta QEMU. El informe nuevo
queda en build/host salvo que se pida `--record`. El segundo coteja el
informe guardado, las dependencias, el [manifiesto](../../kernel/manifest.json)
y los [sitios](../../kernel/services/sites.json). Se alteran 24 posiciones
de control en memoria. Las capturas active y scrubbed usan una parada
insertada en copias del ELF y comprueban las 3584 entradas de siete
tablas, datos y permisos del vecino. Nunca distribuir las variantes.

- KMZ en normal, phenom y perdida de IRQ local. 71 altas y 71 bajas,
  1104 envios, 1098 respuestas y seis descartes. Los descartes son
  cinco trabajadores perdidos y una baja con buzon ocupado. Se observan
  515 respuestas de presion y 354 denegaciones, incluida la doble baja.
- En la ruta normal se fuerzan escritura sobre prestamo, lectura ajena,
  lectura supervisora, #UD y bucle. El diario almacena el total de #PF
  y solo la ultima direccion y codigo. En revoked_page el gestor lee
  0x404000 tras la ultima baja y se observa #PF de usuario, codigo 4.
- KMX tambien al perder el gestor con dos instancias, agotar la sesion,
  escribir en RX, presentar pila invalida, alterar los derechos de la
  fabrica o agotar ambas generaciones. Los dos ultimos casos fuerzan
  la parada de la prueba Rust cuando la creacion se rechaza.
- Las otras cinco pruebas rechazan dos CPU, ausencia de IVRS, MSI
  desactivada, falta de SYSCALL o una exigencia de RAM inalcanzable.

El tercer comando revisa informes locales sin arrancar el equipo. Un
resultado correcto acredita coherencia de los datos revisados. El
[criterio de congelado](../Rule-RING0.md#5-criterio-de-congelado) exige
evidencia del mismo perfil en metal.
