# USB xHCI con AMD-Vi en Q35

Estado `qemu`. La variante del [banco](../tools/usb_bench.py) usa un BSP,
TCG, qemu64 y 128 MiB. El ELF normal queda sin concesion. La sonda USB
tiene el mismo codigo. El banco selecciona un cliente Rust independiente
y prepara el handle 0x10003 antes de entrar al kernel. Es una concesion
de arranque a un unico contexto con retirada terminal. La variante
desactiva SCE y no agrega llamadas al ABI. Los casos de WAIT e INVOKE
se prueban por separado. No existe permiso global.

## Memoria y acceso

| Recurso | Propietario | Coste en RAM |
|---|---|---:|
| Estado, tablas CPU y pilas previas | Ring 0 | 44 KiB |
| 128 entradas de dispositivo de 32 B, incluida 00:05.0 | Ring 0 | 4 KiB |
| 512 entradas de traduccion con una hoja valida | Ring 0 | 4 KiB |
| Cola de invalidaciones, ocupa el marco de la pila B inactiva | Ring 0 | 4 KiB |
| Codigo NASM, 3365 bytes en una pagina | Ring 0 | 4 KiB |
| Codigo Rust de la prueba ABI sin mapear en esta variante | Reserva | 4 KiB |
| Codigo RX del driver, pila y pagina compartida de DMA | Ring 3 | 12 KiB |
| Total de la imagen residente | | 76 KiB |

El perfil anterior reservaba 60 KiB. Se agregaron cuatro marcos fisicos,
dos tablas y dos paginas del servicio. La cola exige una base alineada y
una vida exclusiva. Ocupar el marco 14 en lugar de agregar un quinto
marco evita solapar la cola con la pila de un cliente vivo. Un futuro
servicio simultaneo con B exige medir de nuevo. El coste del dominio
es 714 bytes NASM dentro de los 4096 criticos. Los registros MMIO ocupan
8 KiB de direcciones de supervisor y 12 KiB de usuario aparte.

1. [Ring 0](../kernel/memory/domain.inc) coteja el handle, las identidades
   PCI de AMD-Vi y xHCI, y el BAR fijo. Deshabilita bus master y deja
   INTx desactivado. La unica entrada programada para traduccion es
   00:05.0, dominio 1. El dispositivo usa IOVA 0x1000 a 0x1fff.
   La prueba no concede autoridad sobre otras funciones PCI.
2. H[12] y H[13] dan acceso supervisor a las paginas de control y cola
   en 0xfed80000 y 0xfed82000. H[14] permite retirar la hoja. Se activa
   la cola de comandos y la traduccion. El banco exige la invalidacion
   de la entrada antes de aceptar el resultado de la prueba. El
   [modelo AMD-Vi de QEMU](https://github.com/qemu/qemu/blob/master/hw/i386/amd_iommu.c)
   usa esa orden para cambiar de modo con `dma-remap=on`.
3. El driver recibe RX en 0x404000, RW/NX en 0x405000 y tres paginas
   del BAR desde 0x406000 con PCD/PWT y NX. La pagina MSI-X queda fuera.
   Se recarga CR3 y se activa bus master antes de IRETQ. La pila con
   el registro de eventos empieza en 0x402000. Sin segunda tarea.
4. [Rust](../ring3/drivers/xhci/main.rs) reinicia el controlador. Los
   [anillos](../ring3/drivers/xhci/rings.rs) usan accesos volatiles
   alineados, barreras y limites fijos. El driver direcciona dos slots,
   lee configuraciones de 34 bytes, exige HID boot en puertos 5 y 6,
   configura EP1 IN y recibe informes de 8 y 4 bytes. Se verifican
   ciclo, tipo, slot, direccion, endpoint y resultado de los TRB.
   El perfil usa el formato de informes de los
   [HID emulados](https://github.com/qemu/qemu/blob/master/hw/usb/dev-hid.c)
   con el [xHCI de QEMU](https://github.com/qemu/qemu/blob/master/hw/usb/hcd-xhci.c).
   No negocia protocolos de dispositivos arbitrarios.
5. Tras cuatro informes o error, Rust solicita parada y provoca un #PF
   deliberado contra H[0]. El kernel desactiva bus master y MMIO, relee
   PCI, retira las cinco paginas de usuario, borra la hoja, invalida
   la traduccion, comprueba la cabeza de la cola, borra el handle y
   recarga CR3. KZ marca el cierre. El marco queda en cuarentena.

## Reproduccion y limites

Ejecutar `python -B tools/checkpoint.py` con las herramientas del
[arranque](ARRANQUE-UEFI.md). Los [resultados](../Reports/ring3-xhci.json)
incluyen las huellas de cada variante. QMP envia eventos de entrada,
lee las tablas fisicas, los paquetes DMA y la salida del cliente.
La traza AMD-Vi permite comprobar el destino de las traducciones.

| Caso | Resultado exigido |
|---|---|
| hid | A pulsada y liberada, boton izquierdo con dx=7 y dy=-4, boton liberado |
| outside_dma | La lectura de un TRB fuera de la hoja produce fallos 0x2080 a 0x208c y vence la espera |
| missing_handle | K! sin entrar al driver ni activar el dominio |
| wrong_device | Mismo ELF con puertos invertidos. Error de descriptor 0x38 y retirada |

El sondeo activo tiene cotas, usa CPU y sirve para cuatro informes. Quedan
pendientes IRQ USB, servicio continuo, reconexion y reinicio sin teclas
retenidas. No activar este perfil en metal. Requiere descubrir IVRS,
grupos y alias PCI, MMIO y capacidades reales, controlar interrupciones
y verificar drenaje antes de reciclar memoria. Una cabeza avanzada en
este emulador no acredita finalizacion de DMA en un equipo fisico.
