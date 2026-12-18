# Kernel de ORQUESTADOR

Contrato de implementacion en [Rule-RING0](../Doc/Rule-RING0.md).

| Carpeta | Responsabilidad | Estado |
|---|---|---|
| `boot/` | Configuracion UEFI del cargador provisional | QEMU |
| `entry/` | Entrega Limine, despertar BSP y marcador temporal | QEMU |
| `link/` | Mapa ELF64, segmentos y entrada | Host y QEMU |
| `memory/` | Pilas y propiedad de marcos y mapeos | Siete tablas CPU, guardas y [dominio AMD-Vi](../Doc/Dispositivos/USB-Q35.md) en QEMU |
| `cpu/` | Estado CPU, GDT, IDT y TSS | GDT, IDT y TSS con IST1, IST2, IST3 y estado FX en QEMU |
| [cpu/amd/ryzen_5_5600x/](cpu/amd/ryzen_5_5600x/) | Arranque MP, topologia y [MASTER](../Doc/CPU/MASTER-SMP.md) | SMP aislado en QEMU, sin CPL3 |
| `fault/` | Marcos y contencion de excepciones | #UD, #GP, #PF y #DF en QEMU, [relevo tras fallos del emisor B en TCG y WHPX](fault/CONTRACT.md) |
| `abi/` | Puerta CPL3, capacidades y retorno | Tres concesiones, [autorizacion exacta](../Doc/INVOKE.md), WAIT e INVOKE en QEMU |
| `time/` | Reloj, plazo, espera y cambio de contexto | PIT, IRQ0, TSC y WAIT de IRQ10 en perfiles separados de QEMU |
| [`platform/`](../Doc/Arquitectura/PLATAFORMA.md) | Perfil independiente ACPI, prestamo CPL3 y temporizador local de un disparo | QEMU |
| [`input/`](../Doc/Dispositivos/ENTRADA-IPC.md) | Entrada USB, reloj e IPC en bus raiz o con puente | QEMU |
| [`services/`](../Doc/Ring3/SERVICIOS.md) | Reserva de marcos, dos canales y reciclaje de servicios sin DMA | QEMU |
| [`unified/`](../Doc/Arquitectura/UNIFICADO.md) | Gestor y dos trabajadores junto al driver USB con puente | QEMU |
| `probes/` | Sondas independientes del banco | Host |

El [mapa de memoria](memory/CONTRACT.md) y el [perfil CPL3](abi/CONTRACT.md)
describen las reservas y los limites del banco. Ver [plazos y reanudacion](time/CONTRACT.md).
