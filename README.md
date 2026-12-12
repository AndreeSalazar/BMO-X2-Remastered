# ORQUESTADOR

Secuela independiente de BMO-X en el arbol BMO-X2 Remastered. Arranca desde
UEFI con un Ring 0 pequeno escrito en NASM puro y verificado byte por byte.
Su imagen de destino prescinde de Windows, Linux y macOS. El BMO-X2 original
queda como referencia.

## Objetivo

El [contrato Rule-RING0](Doc/Rule-RING0.md) gobierna el
[kernel organizado por modulos](kernel/README.md).
Las [reglas de construccion](Doc/REGLAS.md) fijan la frontera entre los
anillos y el HOST. El
[ABI de Remastered](Doc/ABI.md) asigna WAIT a 0 e INVOKE a 1.

Un nucleo x86-64 para AMD Ryzen 5 5600X (Zen 3, 6 nucleos, 12 hilos) con solo
los mecanismos que Ring 3 necesita para existir:

1. entrada y diagnostico;
2. CPU: GDT, IDT, TSS, MSR y CPUID;
3. memoria: marcos, tablas, NX y permisos;
4. excepciones: #PF, #GP, #UD y #DF;
5. ABI: SYSCALL, WAIT (0), INVOKE (1) y capacidades;
6. tiempo: reloj, temporizador y cambio de contexto.

Nada mas. Sin drivers, sin sistema de archivos, sin red, sin audio y sin UI en
Ring 0.

## Presupuesto

| Recurso | Limite |
|---|---:|
| Codigo Ring 0 | 8192 bytes |
| Datos Ring 0 | 45056 bytes |
| Modulo normal | 2048 bytes |
| Entrada | 512 bytes |

El presupuesto es un trinquete: crece solo con decision del propietario y una
medida del coste.

## Herramientas

- **NASM 3.02** ensambla todo el kernel. LLD enlaza el ELF64.
- **Python 3 + Capstone** verifican el binario emitido.
- **Rust** construye el HOST que coordina el banco desde el anfitrion.
- **QEMU 11.1** para evidencia de emulador.
- **Ryzen 5 5600X** para la evidencia metal, nunca sustituida por QEMU.

## Estado actual

v0: prueba de herramienta. `kernel/probes/halt.asm` emite cuatro bytes
(`cli; hlt; jmp $`) y el verificador comprueba tamano, hash e instrucciones
permitidas. Es un vector plano de host.

El [despertar UEFI](Doc/ARRANQUE-UEFI.md) llega a CPL0 en QEMU, usa su
pila de 4 KiB y dibuja una marca visible. Las tablas GDT e IDT propias
entregan #UD y #GP controlados. #PF usa IST1 y guarda CR2, RIP y el
codigo de error. #DF usa IST2. Siete tablas propias separan el kernel
de un [cliente Rust](kernel/abi/CONTRACT.md) de 267 bytes en CPL3.
El banco observa WAIT inmediato, INVOKE, revocacion y relevo tras #PF.
Ring 0 suma 1,317 bytes NASM y 44 KiB de datos. El cliente ocupa
12 KiB aparte, incluidas dos pilas. Estado `qemu` en un BSP.

El HOST v0 construye la sonda plana, verifica su identidad y su caso
negativo y guarda los resultados por corrida en `build/host/`.

```powershell
python -m pip install capstone==5.0.7
powershell -ExecutionPolicy Bypass -File tools/build.ps1
```

Si Python esta fuera del PATH, pasar `-Python <ruta>` al script.

## Siguiente corte

El siguiente corte requiere un reloj y WAIT con plazo y despertar.
Despues siguen dos tareas reanudables, retirada de recursos y reinicio
del servicio de entrada. El escritorio pertenece a Ring 3. La promocion
a metal requiere repetir el perfil en el Ryzen con evidencia del ELF. La [frontera de drivers](Doc/DRIVERS-RING3.md)
fija los mecanismos compartidos que necesitara Ring 3.

La [revision historica de arranque y HOST](docs/ESTRATEGIA-RING0-HOST.md)
conserva la evidencia de los cuatro proyectos de referencia.
