# BMO-X2 Remastered

Reinicio de Ring 0 con dos reglas: **muy poco codigo** y **CASM como emisor**.

BMO-X2 queda intacto como referencia. Este arbol empieza de cero para probar
que un Ring 0 de pocos kilobytes, emitido por CASM y verificado byte por byte,
puede sostener un Ring 3 real. El ASM se reserva para el nucleo congelado que
CASM aun no puede emitir.

## Objetivo

Las [reglas de construccion](Doc/REGLAS.md) fijan los cortes de arranque
y la frontera entre Ring 0, Ring 3 y HOST. El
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
| Datos Ring 0 | 16384 bytes |
| Modulo normal | 2048 bytes |
| Entrada | 512 bytes |

El presupuesto es un trinquete: crece solo con decision del propietario y una
medida del coste.

## Herramientas

- **CASM** emite el producto Ring 0: fuente, IR, HEX, verificador y manifiesto.
- **NASM 3.02** ensambla solo el nucleo congelado y los prototipos ASM.
- **Python 3 + Capstone** verifican el binario emitido.
- **Rust** construye el HOST que coordina el banco desde el anfitrion.
- **QEMU 11.1** para evidencia de emulador.
- **Ryzen 5 5600X** para la evidencia metal, nunca sustituida por QEMU.

## Estado actual

v0: prueba de herramienta. `kernel/boot/halt.asm` emite cuatro bytes
(`cli; hlt; jmp $`) y el verificador comprueba tamano, hash e instrucciones
permitidas. **No es una imagen de arranque ni producto CASM.**

v1: el [despertar UEFI](Doc/ARRANQUE-UEFI.md) llega a CPL0 en QEMU, usa
su pila de 4 KiB y dibuja una marca visible con 212 bytes de entrada.
Es un prototipo ASM con evidencia `qemu`.

El HOST v0 construye la sonda plana, verifica su identidad y su caso
negativo y guarda los resultados por corrida en `build/host/`.

CASM K0 esta en construccion. Su primera puerta es `data-layout` y
`memory-access`; el detalle esta en `docs/RING0.md`.

```powershell
python -m pip install capstone==5.0.7
powershell -ExecutionPolicy Bypass -File tools/build.ps1
```

Si Python esta fuera del PATH, pasar `-Python <ruta>` al script.

## Siguiente corte

Tras la entrada, el corte de CPU y excepciones instala tablas propias y
comprueba primero #UD con vector y RIP observables.

La [estrategia de arranque y HOST](docs/ESTRATEGIA-RING0-HOST.md) registra
la evidencia de los cuatro proyectos y el orden propuesto para las sondas
NASM, el HOST en Rust y la maduracion de CASM K0.

K0-M1: registros, alineacion, arrays y acceso de memoria con ancho y volatilidad
en CASM. Con eso se escriben GDT, IDT, TSS y tablas de pagina sin offsets
magicos. El prototipo ELF64 ya fija un contrato de entrada para la futura
salida CASM de `linking-image`.
