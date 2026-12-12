# Ring 0 minimo

## Regla de entrada

Un mecanismo entra en Ring 0 si un servicio de Ring 3 necesita privilegio
para usarlo. Todo el codigo se ensambla con NASM segun
[Rule-RING0](../Doc/Rule-RING0.md). El [mapa del kernel](../kernel/README.md)
describe la composicion y el estado de cada carpeta.

## Orden de construccion

| Corte | Modulo | Prueba para avanzar | Presupuesto |
|---|---|---|---:|
| v0 | `halt` | NASM emite, Capstone verifica, hash reproducible | 64 B |
| v1 | `entry` | Limine entra en long mode, pila propia y diagnostico | 512 B |
| v2 | `cpu` | GDT, IDT, TSS, CPUID y MSR base | 1024 B |
| v3 | `fault` | #UD, #GP, #PF y #DF con IST y diario | 1024 B |
| v4 | `mm` | marcos, tablas propias, NX, mapa y desmapa | 2048 B |
| v5 | `abi` | SYSCALL, WAIT (0), INVOKE (1) y capacidad | 2048 B |
| v6 | `time` | APIC, TSC, cambio de contexto e inactividad | 1024 B |

Los objetivos v1-v6 suman 7,680 bytes de codigo y dejan 512 bytes de margen.
Se mide el total real en la imagen enlazada. El contrato de las dos puertas
esta en [Doc/ABI.md](../Doc/ABI.md).

Cada corte se cierra con QEMU. El metal solo se declara cuando la misma imagen
arranca en el Ryzen 5 5600X y la evidencia lo demuestra.

## Excluido de Ring 0

- Drivers de cualquier tipo.
- Sistemas de archivos y red.
- Audio, video, USB, GPU y escritorio.
- Parseo de PE/ELF/SBEF. Ring 0 recibe regiones ya validadas y solo las mapea.
- Planificador complejo. Primero un contexto, despues varios.

## Verificacion

`kernel/manifest.json` declara cada modulo:

- fuente y binario;
- hash SHA-256 del binario;
- bytes y limite;
- instrucciones permitidas;
- caso negativo por modulo;
- evidencia;
- limites de lo que la prueba no acredita.

`tools/verify.py` desensambla los bytes con Capstone y rechaza:

- bytes que no decodifican;
- instrucciones fuera de la lista permitida;
- modulos por encima del limite;
- suma de codigo por encima del presupuesto.

El verificador se prueba con casos negativos: `syscall` inyectado, binario
truncado y modulo sobredimensionado deben ser rechazados.

Las dependencias de NASM y las huellas de fuentes se registran por corrida.
Las instrucciones nuevas exigen una justificacion de efectos y un caso
adverso antes de ampliar el perfil del verificador.

## Ryzen 5 5600X

- Zen 3, familia 19h, 6 nucleos y 12 hilos, x86-64-v3.
- Ring 0 usa la linea base x86-64; no usa AVX ni SSE para politica.
- NX, WP, SMEP, SMAP, PCID, FSGSBASE y UMIP se detectan por CPUID y se activan
  solo si existen.
- Reloj: TSC invariante. Temporizador: APIC. SVM y AMD-Vi no entran en el
  nucleo minimo; llegaran como modulos separados si un servicio los pide.
- Primero BSP. Los AP se despiertan por INIT/SIPI en un corte posterior.
- El firmware es UEFI. Limine entrega long mode, mapa de memoria y framebuffer;
  no es parte de Ring 0.
