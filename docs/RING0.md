# Ring 0 minimo

## Regla de entrada

Un mecanismo entra en Ring 0 solo si Ring 3 no puede resolverlo sin privilegio.
Si puede, vive en Ring 3. No hay excepciones por comodidad.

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

## Madurez de CASM: perfil K0

CASM no necesita ser un compilador de C completo. Necesita emitir el subconjunto
que el nucleo exige, con IR, codificador, verificador y evidencia.

Estado medido en BMO-X2 (11-12-2026): 49 elementos base del catalogo
implementados; 7 capacidades del kernel planificadas; de 16 requisitos, 2
heredados, 7 parciales y 7 requeridos.

| Puerta | Capacidad | Cierre medible | Caso negativo |
|---|---|---|---|
| K0-M1 | `data-layout` + `memory-access` | records, arrays, alineacion, offsets, load/store 8-64, volatile | campo desalineado, alias o rango fuera de region rechazado |
| K0-M2 | `privileged-cpu` | CPUID, CR0/CR3/CR4, EFER, GS, descriptores | MSR o CR no declarado rechazado; #GP contenido |
| K0-M3 | `exceptions` | IDT, TSS, marco de entrada, `iretq`, IST | marco malformado rechazado |
| K0-M4 | `linking-image` | simbolos, relocaciones, RX/RW/NX, entrada | simbolo sin resolver o region W+X rechazado |
| K0-M5 | `privilege-transition` | SYSCALL/SYSRET, cambio de GS, pila de usuario | puntero de usuario al kernel rechazado |
| K0-M6 | `mmio` + `atomics` + tiempo | APIC, TSC, `lock`, `cmpxchg`, barreras | acceso reordenado o sin barrera rechazado |

Orden: M1, M2, M3, M4, M5, M6. Cada puerta exige fuente, IR, vector
independiente, bytes, verificador, caso negativo y evidencia QEMU. El metal
solo se declara al repetir la misma imagen en el Ryzen.

El verificador no comparte tablas con el emisor. Cada instruccion nueva necesita
su vector y su mutacion rechazada; una instruccion desensamblada no acredita su
semantica.

Lo que CASM **no** necesita para madurar: floats, varargs, heap, enlace
dinamico, optimizacion, C completo ni toda la ISA x86-64.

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
