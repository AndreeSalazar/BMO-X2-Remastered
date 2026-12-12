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
El banco ABI ejecuta 96 llamadas en cuatro escenarios de usuario. Si B senala,
A despierta. Si B se queda en un bucle, IRQ0 interrumpe B y A recibe
timeout. Si B falla antes de senalar, A recibe denied y puede continuar.
QEMU verifica la retirada de las tres concesiones, la nueva generacion
del handle local y los valores privados de XMM0.
### Que puede hacer INVOKE

Ring 0 acepta solo las [operaciones declaradas](Doc/INVOKE.md). Un
handle identifica un permiso concreto del contexto activo. Cada uso
comprueba los 64 bits del token, el objeto, su generacion y los derechos
exactos. Ni el escritorio ni el HOST tienen privilegios por identidad.

| Concesion del banco | Permiso efectivo |
|---|---|
| A, 0x10001 | Esperar, activar o revocar el evento local |
| A, 0x20001 tras revocar | Solo esperar. El token anterior deja de valer |
| A, 0x10002 | Esperar al emisor |
| B, 0x20002 | Senalar mientras A espera |
| USB, 0x10003 en su perfil separado | Solo WAIT del dispositivo |

La [prueba de autoridad](ring3/probes/authority.rs) sustituye al cliente
ABI en su propia corrida. Sus 32 llamadas comprueban, entre otros casos,
que un token ajeno falle y una revocacion invalida conserve la senal.
Las tres concesiones ABI ocupan 48 bytes dentro de la pagina de estado.
La delegacion y la solicitud interactiva de permisos siguen en diseno.

El [servicio USB persistente](Doc/USB-Q35.md) procesa teclado y mouse en
Rust CPL3. Duerme en WAIT hasta recibir IRQ10. Si se retira un dispositivo,
libera sus entradas y el otro sigue disponible. Las pruebas cubren los dos
puertos vacios, la reconexion en orden inverso y la recuperacion tras un
comando DMA denegado. Estado `qemu` en un BSP.

## Peso y consumo del perfil USB

| Componente | Bytes de codigo | RAM reservada |
|---|---:|---:|
| Ring 0 NASM, incluidos 734 B de dominio y 338 B de interrupciones de dispositivo | 3.723 B | 4 KiB |
| Estado, pilas y tablas CPU | | 44 KiB |
| Tabla de dispositivos, tabla de E/S y cola AMD-Vi | | 12 KiB |
| Servicio Rust, dos paginas RX | 4.837 B | 8 KiB |
| Pila de usuario y pagina DMA | | 8 KiB |
| Total residente | 8.560 B | **76 KiB** |

Quedan 373 B del limite critico de 4.096 B. El ELF ocupa 42.128 B en
disco. El perfil USB reutiliza los marcos del cliente ABI y la pila B.
Los 20 KiB de ventanas MMIO y los 128 MiB asignados a la maquina virtual
se contabilizan aparte. La reserva de 76 KiB excluye firmware y cargador.

| Fase medida en Q35 con TCG | Duracion | CPU acumulada de QEMU | Uso sobre una CPU logica |
|---|---:|---:|---:|
| Reposo, cero IRQ10 durante la muestra | 2,0005 s | 0,0000 s | 0,00 % |
| Actividad, 85 eventos y cambios de puerto | 0,6789 s | 0,2969 s | 43,73 % |

La [corrida registrada](Reports/ring3-xhci.json) contabilizo 90 IRQ10 en
la sesion persistente completa. Los tiempos miden el proceso QEMU del
anfitrion, incluida la emulacion y el monitor. Son muestras cortas y
varian con la carga. El cero en reposo indica que el contador no registro
incremento en esa ventana. No se puede atribuir ese porcentaje al kernel.
Potencia en W y temperatura en grados Celsius quedan sin medida por falta
de sensores disponibles.

El [semaforo](Doc/SEMAFOROS.md) distingue pruebas superadas, incertidumbre
y usos bloqueados. El [inventario](Reports/resources.json) justifica cada
modulo y mide lineas, bytes y CPU del banco. El umbral es de 1000 lineas
por fuente. Una unidad indivisible con justificacion y evidencia registrada
puede superarlo sin tope fijo. Hay cero excepciones activas. Los campos de potencia y temperatura sin sensor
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

El banco comprueba el verificador, la biblioteca HID y once arranques por topologia,
con y sin USB, mas seis casos de transporte aislado. Guarda resultados en `build/host`. Usar `--record` para renovar
los [informes del kernel](Reports/ring0-entry.json) y de
[entrada](Reports/ring3-input.json) y de [xHCI](Reports/ring3-xhci.json) tras validar los 28 casos.

Para mantener el servicio activo en QEMU sin inyeccion del banco, ejecutar
el perfil interactivo. La pantalla conserva la marca UEFI. En el monitor,
`x /1wx 0x402024` muestra el contador de eventos y `quit` cierra la VM.

```powershell
python -B tools/wake.py --efi build/limine/limine-binary/BOOTX64.EFI --usb-service
```

## Semaforos por carril

| Carril | Estado y alcance |
|---|---|
| Critico | Verde en Q35 para las concesiones fijas, el dominio DMA, IRQ10, WAIT y la retirada terminal. Rojo para usar ese mapa fijo en hardware fisico. |
| Integracion | Verde en Q35 para desconexion, reconexion y recuperacion del controlador. Amarillo para hubs y reinicio del proceso completo. |
| Recursos | Verde para limites de RAM y codigo. Amarillo para CPU por modulo, potencia y temperatura. |

## Camino al congelado

| Requisito | Evidencia actual | Pendiente |
|---|---|---|
| Tiempo | [PIT, IRQ0, TSC e IST3](kernel/time/CONTRACT.md) en Q35 | Validar reloj y enrutamiento en el equipo objetivo |
| Contextos | Pilas privadas, FXSAVE64 y #PF en ambos sentidos | Fallos fuera de la sonda fija y perfiles de CPU adicionales |
| Autoridad | Rechazo por rol y generacion, revocacion y control del estado | Delegacion acotada y reinicio de instancias |
| Entrada | Servicio persistente xHCI, IRQ10, reconexion y reinicio del controlador | Reinicio del proceso tras fallo fatal, linea silenciosa y hardware fisico |
| Metal | Pendiente | Captura independiente del Ryzen con huellas de cada imagen |

El [criterio de congelado](Doc/Rule-RING0.md#5-criterio-de-congelado)
mantiene abierto el perfil mientras falte evidencia. El escritorio se
construira en Ring 3 sobre los servicios ya aislados.

La [revision historica de arranque y HOST](docs/ESTRATEGIA-RING0-HOST.md)
conserva la evidencia de los cuatro proyectos de referencia.
