# Kernel de ORQUESTADOR

Contrato de implementacion en [Rule-RING0](../Doc/Rule-RING0.md).

| Carpeta | Responsabilidad | Estado |
|---|---|---|
| `boot/` | Configuracion UEFI del cargador provisional | QEMU |
| `entry/` | Entrega Limine, despertar BSP y marcador temporal | QEMU |
| `link/` | Mapa ELF64, segmentos y entrada | Host y QEMU |
| `memory/` | Pilas y propiedad de marcos y mapeos | Pila en QEMU, mapeo propio en diseno |
| `cpu/` | Estado CPU, GDT, IDT y TSS | GDT, IDT y TSS con IST1 tempranas en QEMU |
| `fault/` | Marcos y contencion de excepciones | #UD, #GP y #PF fatales en QEMU, contencion en diseno |
| `abi/` | Puerta CPL3, capacidades y retorno | Diseno |
| `time/` | Reloj, plazo, espera y cambio de contexto | Diseno |
| `probes/` | Sondas independientes del banco | Host |

La imagen verificada se compone de entrada, entrega Limine, pila de
arranque, pila de emergencia y tablas y diario para #UD, #GP y #PF. El enlazador fija la
imagen, y el banco observa su ejecucion. ABI y tiempo permanecen en diseno.
