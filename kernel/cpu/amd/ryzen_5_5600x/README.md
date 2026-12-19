# AMD Ryzen 5 5600X

La carpeta separa el contrato de esta CPU de la politica de aplicaciones.
Cada fila describe una dependencia del perfil y el motivo de conservarla.

| Carpeta | Contenido | Para que se usa |
|---|---|---|
| [bootstrap](bootstrap) | boot.asm y boot.ld | Directorio de Limine MP, pila inicial y limites del ELF |
| [identity](identity) | profile.inc | Firma, limites y disposicion de cada pagina de MASTER |
| [topology](topology) | topology.inc y parked.inc | Validacion por ejecutor en MP o mascara de LAPIC en MADT |
| [pair](pair) | entry, context, gate, wake, memory, channel, mailbox, barrier, reopen y boot.ld | Dos parejas CPL3, 64 intercambios por sesion y retirada entre CPU |
| [local](local) | layout, map, tables, traps, timer, switch y coherence | Relojes, preempcion FX y retirada por NMI en QEMU |
| [smp](smp) | master.inc y worker.inc | Reparto y acuse por generacion |
| [ipi](ipi) | memory.inc, local.inc y rounds.inc | Mapa privado, identidad, espera y despertares selectivos de la SONDA 03 |
| [services](services) | entry, board, clock y state | Entrada visual, inventario, contador y recibos de la SONDA 04 |
| [diagnostics](diagnostics) | work.inc, survey.inc, master_ap.inc y survey.ld | Suma unica, lectura BSP y prueba selectiva de AP 02 |
| [contracts](contracts) | Registros JSON de sitios | Escrituras, referencias, instrucciones especiales y destinos del enlace |

| Perfil | Camino a la imagen | Evidencia |
|---|---|---|
| amd_pair | bootstrap, identity, topology, local, pair y plantilla Rust | [Servicios simultaneos](../../../../Reports/amd-pair.json) |
| amd_dispatch | amd_pair con apertura y LAPIC para master.rs | [Reparto en Rust](../../../../Doc/Ring3/MASTER-RUST.md) |
| amd_local | bootstrap, identity, topology, local y smp | [HPET, FX y NMI](../../../../Reports/amd-local.json) |
| amd_master | bootstrap, identity, topology y smp | [Ocho rondas](../../../../Reports/amd-master.json) |
| amd_mp | bootstrap, topology y diagnostics/work.inc | [Suma inicial](../../../../Reports/amd-mp.json) |
| ryzen_survey | metal/boot.asm, diagnostics/survey.inc y topology/parked.inc | [Panel del BSP](../../../../Reports/ryzen-survey.json) |
| ryzen_ap | ryzen_survey con peticion MP y diagnostics/master_ap.inc | [MASTER y APIC 02](../../../../Doc/Metal/SONDA-AP.md) |
| ryzen_ipi | Directorio MP de ryzen_ap, mapa, tablas locales y ocho rondas | [MASTER e IPI](../../../../Doc/Metal/SONDA-IPI.md) |
| ryzen_rust | Directorio MP, ACPI, services, local, pair y master.rs | [MASTER y dos servicios](../../../../Doc/Metal/SONDA-RUST.md) |
| parked | input, unified y topology/parked.inc | [Servicios de un BSP](../../../../Reports/parked.json) |

El [manifiesto](../../../manifest.json) enlaza cada perfil con su contrato.
El [banco MASTER](../../../../tools/amd/master_bench.py) comprueba el reparto
sin incluir Python en el destino. Ver [MASTER y SMP](../../../../Doc/CPU/MASTER-SMP.md).

Ver [topologia medida y prioridades para metal](../../../../Doc/CPU/RYZEN-METAL.md).
