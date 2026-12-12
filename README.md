# ORQUESTADOR

Secuela independiente de BMO-X en el arbol BMO-X2 Remastered. Arranca desde
UEFI con un Ring 0 pequeno escrito en NASM puro y verificado byte por byte.
Su imagen de destino prescinde de Windows, Linux y macOS. El BMO-X2 original
queda como referencia.

## Por que congelar Ring 0

El escritorio necesita recibir eventos, compartir memoria autorizada y
sobrevivir al reinicio de un servicio. Si cada driver agrega privilegios
o cambia el ABI, una actualizacion de teclado obliga a revisar el kernel.
Por eso Ring 0 controla aislamiento, tiempo y autoridad. Ring 3 interpreta
los dispositivos, transforma eventos y decide el foco de las ventanas.

Congelar significa fijar los bytes verificados, las dos llamadas, los
permisos y las pruebas de un perfil demostrado en el Ryzen. Una ampliacion
privilegiada vuelve a abrir ese perfil y exige medir y probar el cambio.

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
| Datos Ring 0 | 57344 bytes |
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
de un [cliente Rust](kernel/abi/CONTRACT.md) de 2,041 bytes en CPL3.
El banco ejecuta 64 llamadas en tres escenarios de usuario. Si B senala,
A despierta. Si B se queda en un bucle, IRQ0 interrumpe B y A recibe
timeout. Si B falla antes de senalar, A recibe denied y puede continuar.
QEMU verifica la retirada de las tres concesiones, la nueva generacion
del handle local y los valores privados de XMM0.
Ring 0 suma 3,365 bytes NASM. Quedan 731 bytes de codigo critico.
El [perfil xHCI y AMD-Vi](Doc/USB-Q35.md) recibe teclado y mouse USB
en Rust CPL3 dentro de QEMU. Usa 56 KiB de datos privilegiados, 8 KiB
nuevos de tablas y 4 KiB de cola que sustituyen a la pila B. El ELF
reserva 76 KiB de RAM en total. Estado `qemu` en un BSP.

El [semaforo](Doc/SEMAFOROS.md) distingue pruebas superadas, incertidumbre
y usos bloqueados. El [inventario](Reports/resources.json) justifica cada
modulo y mide lineas, bytes y CPU del banco. El maximo es de 1000 lineas
por archivo de codigo. Los campos de potencia y temperatura sin sensor
se conservan como `null`.

El HOST v0 construye la sonda plana, verifica su identidad y su caso
negativo y guarda los resultados por corrida en `build/host/`.

```powershell
python -m pip install capstone==5.0.7
powershell -ExecutionPolicy Bypass -File tools/build.ps1
```

Si Python esta fuera del PATH, pasar `-Python <ruta>` al script.

## Repetir y evaluar el congelado

Tras [preparar Limine y las herramientas](Doc/ARRANQUE-UEFI.md), ejecutar
desde la raiz del proyecto.

```powershell
python -B tools/checkpoint.py
```

El banco comprueba el verificador, la biblioteca HID y diez arranques con
y sin USB, mas cuatro casos de transporte aislado. Guarda resultados en `build/host`. Usar `--record` para renovar
los [informes del kernel](Reports/ring0-entry.json) y de
[entrada](Reports/ring3-input.json) y de [xHCI](Reports/ring3-xhci.json) tras validar los 24 casos.

| Requisito | Evidencia actual | Pendiente |
|---|---|---|
| Tiempo | [PIT, IRQ0, TSC e IST3](kernel/time/CONTRACT.md) en Q35 | Validar reloj y enrutamiento en el equipo objetivo |
| Contextos | Pilas privadas, FXSAVE64 y #PF en ambos sentidos | Fallos fuera de la sonda fija y perfiles de CPU adicionales |
| Autoridad | Reciclaje del slot local con menos derechos y rechazo del token viejo | Retirada de recursos reales |
| Entrada | HID sintetico y cuatro informes USB por xHCI en CPL3 con aislamiento DMA | IRQ USB, reconexion, reinicio y hardware fisico |
| Metal | Pendiente | Captura independiente del Ryzen con huellas de cada imagen |

El [criterio de congelado](Doc/Rule-RING0.md#5-criterio-de-congelado)
mantiene abierto el perfil mientras falte evidencia. El escritorio se
construira en Ring 3 sobre los servicios ya aislados.

La [revision historica de arranque y HOST](docs/ESTRATEGIA-RING0-HOST.md)
conserva la evidencia de los cuatro proyectos de referencia.
