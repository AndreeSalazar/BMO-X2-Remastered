# USB xHCI con AMD-Vi en Q35

El [banco de entrada integrado](ENTRADA-IPC.md) agrega otro proceso Rust,
[inventario ACPI y PCI](../Metal/INVENTARIO-ACPI.md), IPC, preempcion xAPIC,
rescate HPET y retirada con un reinicio. Las direcciones y la IRQ fijas
de este documento pertenecen al perfil USB aislado.

Estado `qemu`. La variante del [banco](../../tools/input/usb_bench.py) usa un BSP,
TCG, qemu64 y 128 MiB. El ELF normal queda sin concesion. La sonda USB
tiene el mismo codigo. El banco selecciona un cliente Rust independiente
y prepara el handle 0x10003 antes de entrar al kernel. Es una concesion
de arranque para un unico contexto. El servicio usa WAIT(0) sobre el
handle del dispositivo. El banco ABI de dos clientes conserva sus dos
llamadas. No existe permiso global.

## Memoria y acceso

| Recurso | Propietario | Coste en RAM |
|---|---|---:|
| Estado, tablas CPU y pilas previas | Ring 0 | 44 KiB |
| 128 entradas de dispositivo de 32 B, incluida 00:05.0 | Ring 0 | 4 KiB |
| 512 entradas de traduccion con una hoja valida | Ring 0 | 4 KiB |
| Cola de invalidaciones, ocupa el marco de la pila B inactiva | Ring 0 | 4 KiB |
| Codigo NASM, 3900 bytes en una pagina | Ring 0 | 4 KiB |
| Servicio RX de 4837 bytes, pila y pagina DMA | Ring 3 | 16 KiB |
| Total de la imagen residente | | 76 KiB |

La reserva permanece en 76 KiB. El marco 12 sustituye al cliente ABI
en el ELF de servicio. El verificador coteja el SHA-256 del codigo Rust
de ambas paginas juntas. La cola exige una base alineada y
una vida exclusiva. Ocupar el marco 14 en lugar de agregar un quinto
marco evita solapar la cola con la pila de un cliente vivo. Un futuro
servicio simultaneo con B exige medir de nuevo. El coste del dominio
es 734 bytes NASM y el de la ruta IRQ10 es de 338 bytes dentro de los 4096 criticos. Los registros MMIO ocupan
8 KiB de direcciones de supervisor y 12 KiB de usuario aparte.

1. [Ring 0](../../kernel/memory/domain.inc) coteja el handle, las identidades
   PCI de AMD-Vi y xHCI, y el BAR fijo. Deshabilita bus master y deja
   INTx desactivado durante la preparacion. La unica entrada programada para traduccion es
   00:05.0, dominio 1. El dispositivo usa IOVA 0x1000 a 0x1fff.
   La prueba no concede autoridad sobre otras funciones PCI.
2. H[12] y H[13] dan acceso supervisor a las paginas de control y cola
   en 0xfed80000 y 0xfed82000. H[14] permite retirar la hoja. Se activa
   la cola de comandos y la traduccion. El banco exige la invalidacion
   de la entrada antes de aceptar el resultado de la prueba. El
   [modelo AMD-Vi de QEMU](https://github.com/qemu/qemu/blob/master/hw/i386/amd_iommu.c)
   usa esa orden para cambiar de modo con `dma-remap=on`.
3. El driver recibe RX en 0x403000 y 0x404000, RW/NX en 0x405000 y tres paginas
   del BAR desde 0x406000 con PCD/PWT y NX. La pagina MSI-X queda fuera.
   El PIC se prepara para IRQ10 y se activa INTx con bus master tras recargar CR3. La pila con
   el registro de eventos empieza en 0x402000. Sin segunda tarea.
4. [Rust](../../ring3/drivers/xhci/main.rs) reinicia el controlador. Los
   [anillos](../../ring3/drivers/xhci/rings.rs) usan accesos volatiles
   alineados, barreras y limites fijos. El driver direcciona dos slots,
   lee configuraciones de 34 bytes, exige HID boot en puertos 5 y 6,
   configura EP1 IN y recibe informes de 8 y 4 bytes. Se verifican
   ciclo, tipo, slot, direccion, endpoint y resultado de los TRB.
   El perfil usa el formato de informes de los
   [HID emulados](https://github.com/qemu/qemu/blob/master/hw/usb/dev-hid.c)
   con el [xHCI de QEMU](https://github.com/qemu/qemu/blob/master/hw/usb/hcd-xhci.c).
   No negocia protocolos de dispositivos arbitrarios.
5. En la variante limitada de cuatro informes o ante un error fatal, Rust solicita parada y provoca un #PF
   deliberado contra H[0]. El kernel desactiva bus master y MMIO, relee
   PCI, retira las cinco paginas de usuario, borra la hoja, invalida
   la traduccion, comprueba la cabeza de la cola, borra el handle y
   recarga CR3. KZ marca el cierre. El marco queda en cuarentena.

## Reproduccion y limites

Ejecutar `python -B tools/checkpoint.py` con las herramientas del
[arranque](../Arquitectura/ARRANQUE-UEFI.md). Los [resultados](../../Reports/ring3-xhci.json)
incluyen las huellas de cada variante. QMP envia eventos de entrada,
lee las tablas fisicas, los paquetes DMA y la salida del cliente.
La traza AMD-Vi permite comprobar el destino de las traducciones.

| Caso | Resultado exigido |
|---|---|
| hid | A pulsada y liberada, boton izquierdo con dx=7 y dy=-4, boton liberado |
| outside_dma | La lectura de un TRB fuera de la hoja produce fallos 0x2080 a 0x208c y vence la espera |
| missing_handle | K! sin entrar al driver ni activar el dominio |
| wrong_device | Mismo ELF con puertos invertidos. Error de descriptor 0x38 y retirada |
| persistent | 85 eventos, dos segundos dormido, desconexion independiente y reconexion en orden inverso |
| recovery | DMA rechazado en la primera orden, reinicio del controlador y misma prueba persistente |

## Servicio persistente

El [servicio Rust](../../ring3/drivers/xhci/service.rs) admite una entrada
pendiente en cada endpoint y conserva el estado de los dos HID por
separado. Configura SET_IDLE(0) antes de publicar el puerto. El
[modelo HID de QEMU](https://github.com/qemu/qemu/blob/master/hw/usb/dev-hid.c)
activa la entrada del mouse con esta peticion. Cada anillo de transferencia
usa dos posiciones y un enlace con cambio de ciclo. El anillo de eventos
tiene 32 entradas. El diario en 0x402100 conserva los ultimos 64 eventos,
con contador en 0x402024 y mascara de dispositivos en 0x402028.

El codigo CPL3 acusa la interrupcion, revisa cambios de puerto, consume
eventos y espera por [IRQ10](../../kernel/time/CONTRACT.md). El PIC mantiene
la fuente enmascarada mientras Rust procesa los eventos. Solo se sondea
con cota durante comandos y cambios de estado del controlador. Un
desenchufe sintetiza las liberaciones pendientes, deshabilita el slot
y conserva al otro dispositivo. Con ambos ausentes se vuelve a WAIT.
Al reconectar se comprueba el descriptor y se reconstruyen los anillos
del puerto. Se rechaza un descriptor ajeno hasta un cambio de conexion.

El error recuperable de una sesion permite hasta dos reinicios completos
del controlador. Se liberan las entradas retenidas antes de reconstruir
las colas. La prueba de recuperacion usa un comando fuera de la hoja
en el primer intento. El banco termina la VM con el servicio dormido
despues de cotejar los eventos, los marcos de retorno y la IRQ. El
servicio no termina al alcanzar un numero de eventos.

Para iniciar QEMU sin inyeccion automatica ni limite de eventos usar
`python -B -m tools wake --efi build/limine/limine-binary/BOOTX64.EFI --usb-service`.
El monitor permite observar el contador con `x /1wx 0x402024` y cerrar con
`quit`. La pantalla conserva el marcador de inicio, sin escritorio.

El reinicio de un proceso perdido, la deteccion de una linea silenciosa
y las topologias con hubs quedan abiertos. No activar este perfil en metal. Requiere descubrir IVRS,
grupos y alias PCI, MMIO y capacidades reales, controlar interrupciones
y verificar drenaje antes de reciclar memoria. Una cabeza avanzada en
este emulador no acredita finalizacion de DMA en un equipo fisico.
