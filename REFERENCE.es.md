# Referencia tecnica en castellano

[Portada en ingles](README.md) | [Sonda actual del Ryzen](Doc/Metal/SONDA-BSP.md)

## ORQUESTADOR

<p align="center">
  <img src="Avatar%20ciberpunk%20de%20monitor%20ne%C3%B3n.png" width="320" alt="Avatar de BMO-X2_R con rostro de monitor, ojos cian y contorno violeta">
  <br>
  <strong>BMO-X2_R</strong>
</p>

El monitor representa la idea de que el sistema pueda observar su propio
estado y explicar sus decisiones. El negro, el cian y el violeta del avatar
guiaran la futura presentacion en Ring 3. El PNG pertenece al README y
no ocupa memoria en el arranque.

Secuela independiente de BMO-X en el arbol BMO-X2 Remastered. Arranca desde
UEFI con un Ring 0 pequeno escrito en NASM puro y verificado byte por byte.
Su imagen de destino prescinde de Windows, Linux y macOS. El BMO-X2 original
queda como referencia.

**Estado por perfil.** El [diagnostico de ocho marcas](Reports/metal-677ffd5.json)
y el [inventario PCI](Reports/metal-e8fa91a.json) tienen observaciones
en metal. El banco general sigue en QEMU con un solo
procesador de arranque (BSP). Ring 0 permanece abierto. El [perfil de entrada Q35](Doc/Dispositivos/ENTRADA-IPC.md)
descubre [ACPI y PCI](Doc/Metal/INVENTARIO-ACPI.md) y ejecuta xAPIC, USB e IPC
en el mismo arranque. El driver y el lector
Rust se alternan por interrupcion. El driver puede cancelar una espera
del lector con un permiso independiente y el numero de esa espera.
Si se pierde el driver, el lector puede estar en WAIT, interrumpido o
pendiente de su primer turno. Rust puede recuperar el controlador una
vez con un permiso temporal sin DMA. Si falla el lector despues de su
primer WAIT, se reinician los dos clientes con el mismo cupo de un
reinicio. El canal admite dos esperas
simultaneas, una por extremo, y una cuota de envio por tanda.
El IPC general sigue en diseno.

**[USB y servicios en un ELF](Doc/Arquitectura/UNIFICADO.md).** El lector Rust
gestiona dos trabajadores aislados para teclado y raton. Las
[73 pruebas y dos capturas](Reports/unified.json) incluyen retirada
del driver y del gestor, fallos de un trabajador y progreso del otro.
Se conservan WAIT=0 e INVOKE=1. El perfil es para QEMU con puente.

**[AMD familia 19h y SMP](Doc/CPU/AMD-MP.md).** El Ryzen 5 5600X expuso
seis nucleos y doce hilos al consultar CPUID en el anfitrion. El
[ensayo separado](Reports/amd-mp.json) reparte 49152 enteros entre
12 CPU virtuales y verifica cada suma y cada pila. Son 725 B de NASM y
56 KiB de datos. QEMU TCG usa la hoja virtual 0Bh. La ruta nativa del
kernel sigue pendiente. El perfil integrado v1 mantiene un BSP.

**[Ryzen 5 5600X en Q35](Doc/CPU/AMD-MP.md#perfil-integrado-parked).**
La variante [parked](Reports/parked.json) admite la firma medida y doce
identificadores LAPIC. El BSP 0 ejecuta el kernel NASM y los clientes Rust.
Los otros once permanecen detenidos en las dos muestras de cada prueba
de servicios. El nombre del [menu de Limine](kernel/boot/ryzen_5_5600x.conf)
identifica la prueba virtual. La entrada UEFI fisica conserva su diagnostico.
El codigo ocupa 8189 B, de ellos 4096 B criticos. Datos de Ring 0 de 68 KiB,
reserva total de 120 KiB. Quedan 3 B auxiliares y 0 B criticos.
En [1024 ciclos de entrada](Reports/parked.json) QEMU acumulo 6.125 s
de CPU en 14.9635 s de prueba y 0.0156 s en 0.219 s de reposo.
Son tiempos del emulador. Vatios y temperatura sin medir.
[Ver el menu del Ryzen en QEMU](Reports/ryzen-5-5600x-q35.png).

**[Herramientas por area](tools/README.md).** Desde la raiz, ejecutar
`python -B -m tools` para listar comandos y `python -B -m tools dependencies`
para cotejar el [mapa de dependencias](Reports/toolchain.json).
`python -B -m tools review_ring0` comprueba las evidencias locales.

**[USB B en Ryzen](Doc/Metal/USB-B.md).** El [inventario fisico](Reports/metal-e8fa91a.png)
llego a fase 09 con el controlador 2b:00.3 en una rama de cinco miembros.
Se observaron dos permisos de bus maestro heredados y ACS incompleto.
La [segunda prueba fisica](Reports/metal-e007276.png) identifica al
puente 00:08.1 y al xHCI 2b:00.3 con bus maestro heredado. La sonda
preparo 4608 entradas privadas sin publicarlas. Consume 4516 B de NASM
y 176 KiB de datos exclusivos.
Los [13 casos y cuatro controles en QEMU](Reports/usb-b.json) comprueban
el rechazo del grupo y, en otro puerto exclusivo, DMA e IRQ virtuales.
En metal sigue en rojo habilitar DMA o interrupciones de USB B.

**[Cuarentena PCI en Q35](Doc/Dispositivos/CUARENTENA-PCI.md).** En un grupo
sintetico de cinco miembros, BMO retira los permisos, reinicia una vez
el bus secundario y comprueba que los cinco quedaron cerrados.
Los [16 casos](Reports/quarantine.json) incluyen rechazo antes de
escribir y parada tras un cierre parcial. El ensayo separado consume
4698 B de NASM y 32 KiB de datos. QEMU registro 3.0938 s de CPU con
firmware en el caso principal. Potencia y temperatura sin medir. Repetir con
`python -B -m tools quarantine_bench`. No instalar este ELF en la placa.

**[Memoria y rutas del Ryzen](Doc/CPU/RYZEN.md).** Sonda independiente en
QEMU con el inventario de 39 funciones PCI del anfitrion. 707 B de NASM,
148 KiB de datos autorizados solo para el ensayo. Las ocho tablas suman
144 KiB. Se verifican 4608 entradas sin permisos y ocho rutas candidatas
de interrupcion. Ambos xHCI siguen bloqueados para DMA en metal.

**[Servicios en Q35](Doc/Ring3/SERVICIOS.md).** En un arranque independiente,
un gestor Rust puede crear dos instancias de una imagen Rust verificada,
enviar una palabra a cada una y prestarles paginas distintas. Ring 0
recupera los marcos si una instancia falla o agota su plazo. El gestor
puede reemplazarla sin reiniciar a la otra. [Resultados](Reports/services.json).

**Primero se termina y se valida Ring 0.** La contencion de fallos
CPL3 cubre clientes concretos y sigue pendiente para procesos generales.
El [planificador de plataforma](Doc/Arquitectura/PLATAFORMA.md#planificador-minimo-con-preempcion)
ya alterna dos contextos Rust por interrupcion en QEMU. La ampliacion del HOST para aplicaciones y
los servicios de compatibilidad quedan para despues del cierre del perfil.

- [Pendientes y orden de trabajo](#camino-al-congelado)
- [Comunicacion entre procesos](#ipc-para-el-escritorio)
- [FAT32 y primera prueba fisica](#fat32-y-uefi)
- [Criterios para cerrar la primera version](#cierre-del-perfil-v1)
- [Futuro de HOST, PROTON-X y CASA en Rust](#host-proton-x-y-casa-en-rust)
- [VERRANO, shaders .BSF y juegos en Ring 3](Doc/Ring3/VERRANO.md)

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
| Excepcion exclusiva de input_bridge en Q35 | 69632 bytes de datos |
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

El [despertar UEFI](Doc/Arquitectura/ARRANQUE-UEFI.md) llega a CPL0 en QEMU, usa su
pila de 4 KiB y dibuja una marca visible. Las tablas GDT e IDT propias
entregan #UD y #GP controlados. #PF usa IST1 y guarda CR2, RIP y el
codigo de error. #DF usa IST2. Siete tablas propias separan el kernel
de un [cliente Rust](kernel/abi/CONTRACT.md) de 2,041 bytes en CPL3.
El banco ABI ejecuta 208 llamadas en once escenarios de usuario por topologia TCG. Si B senala,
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

El [servicio USB persistente](Doc/Dispositivos/USB-Q35.md) procesa teclado y mouse en
Rust CPL3. Duerme en WAIT hasta recibir IRQ10. Si se retira un dispositivo,
libera sus entradas y el otro sigue disponible. Las pruebas cubren los dos
puertos vacios, la reconexion en orden inverso y la recuperacion tras un
comando DMA denegado. Estado `qemu` en un BSP.

## Peso y consumo del perfil USB

| Componente | Bytes de codigo | RAM reservada |
|---|---:|---:|
| Ring 0 NASM, incluidos 734 B de dominio y 338 B de interrupciones de dispositivo | 3.900 B | 4 KiB |
| Estado, pilas y tablas CPU | | 44 KiB |
| Tabla de dispositivos, tabla de E/S y cola AMD-Vi | | 12 KiB |
| Servicio Rust, dos paginas RX | 4.837 B | 8 KiB |
| Pila de usuario y pagina DMA | | 8 KiB |
| Total residente | 8.737 B | **76 KiB** |

Quedan 196 B del limite critico de 4.096 B. El ELF ocupa 42.128 B en
disco. El perfil USB reutiliza los marcos del cliente ABI y la pila B.
Los 20 KiB de ventanas MMIO y los 128 MiB asignados a la maquina virtual
se contabilizan aparte. La reserva de 76 KiB excluye firmware y cargador.

| Fase medida en Q35 con TCG | Duracion | CPU acumulada de QEMU | Uso sobre una CPU logica |
|---|---:|---:|---:|
| Reposo, cero IRQ10 durante la muestra | 2,0002 s | 0,0000 s | 0,00 % |
| Actividad, 85 eventos y cambios de puerto | 0,6537 s | 0,2344 s | 35,86 % |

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

Tras [preparar Limine y las herramientas](Doc/Arquitectura/ARRANQUE-UEFI.md), ejecutar
desde la raiz del proyecto.

```powershell
python -B -m tools test_fault_contract
python -B tools/checkpoint.py
```

La primera orden prueba el lector de marcos en el anfitrion. Rechaza
cambios de vector, registros, pila y codigo de error. Comprueba que el
vector cero corresponde a #DE y que un UD2 de control no se atribuye
a la excepcion buscada.

El banco comprueba el verificador, la biblioteca HID y dieciocho arranques por topologia,
con y sin USB, mas seis casos de transporte aislado. El informe actual
registra ademas 68 alteraciones rechazadas por el verificador en el host.
Guarda resultados en `build/host`. Usar `--record` para renovar
los [informes del kernel](Reports/ring0-entry.json) y de
[entrada](Reports/ring3-input.json) y de [xHCI](Reports/ring3-xhci.json) tras ejecutar los 42 casos de TCG.

Para repetir las siete pruebas de excepcion de B tambien con aceleracion
WHPX en un anfitrion compatible, ejecutar
`python -B tools/checkpoint.py --whpx --record`. Son 49 arranques en total,
sin contar el ensayo independiente del menu. La seccion `whpx.cases` del
[informe](Reports/ring0-entry.json) usa los mismos ELF de TCG. El banco
sin WHPX registra solo los resultados de TCG. No se mezclan los perfiles.

Para mantener el servicio activo en QEMU sin inyeccion del banco, ejecutar
el perfil interactivo. La pantalla conserva la marca UEFI. En el monitor,
`x /1wx 0x402024` muestra el contador de eventos y `quit` cierra la VM.

```powershell
python -B -m tools wake --efi build/limine/limine-binary/BOOTX64.EFI --usb-service
```

## Que CPU admite el perfil integrado

El contrato de entrada exige x86-64 y un procesador logico habilitado.
[CPUID](Doc/Dispositivos/ENTRADA-IPC.md#cpu-admitida-y-camino-a-smp) comprueba las
funciones usadas por el kernel antes del primer acceso a MSR. QEMU
probo el mismo ELF con Nehalem y Phenom, un BSP, xAPIC, HPET y AMD-Vi.
Sin MMX o SYSCALL el kernel para. Dos vCPU tambien provocan rechazo
al comprobar MADT. El planificador alterna dos procesos en una CPU.
SMP requiere otro perfil con arranque de los demas procesadores,
estado por CPU y coordinacion de memoria, interrupciones e IPC.
El modelo Intel de la prueba usa AMD-Vi virtual. VT-d sigue pendiente.

## Entrada USB e IPC en Q35

El [banco integrado](Doc/Dispositivos/ENTRADA-IPC.md) ejecuta ambos clientes en un
mismo arranque. El driver tiene xHCI, envio y control de cancelacion.
El lector solo recibe palabras. En el [informe de 63 casos](Reports/input.json)
se prueban saturacion, accesos denegados, espera con INTx silenciada,
desconexion y reconexion, cierre y reinicio con una tecla y un boton
pulsados. Si el driver cae con xHCI activo, el lector en WAIT libera
ambas entradas. El [reset en Rust](Doc/Dispositivos/ENTRADA-IPC.md#retirada-y-recuperacion)
solo recibe la primera pagina del BAR, sin DMA ni bus master. Ring 0
comprueba la parada antes de activar otro marco y otros handles.
Un segundo fallo agota el cupo. Si falla la recuperacion, tampoco se
publica el segundo marco.

Si el lector falla o agota 16 turnos tras haber esperado, se retira
la sesion, se limpian la pila y el estado FX y se entrega un handle
nuevo. Rust marca el inicio del diario con 0x40000 para soltar todas
las entradas anteriores. El contenido del diario perdido no se recupera.
Si el propio lector cae antes de su primer WAIT se termina el servicio.

Cada cambio de dominio requiere una [confirmacion de AMD-Vi](Doc/Dispositivos/ENTRADA-IPC.md#confirmacion-de-amd-vi)
en memoria supervisora y la posicion esperada de la cola. Se probaron
la ausencia de escritura al iniciar y tres confirmaciones obsoletas.
Las cuatro rutas terminan con cero permisos y sin hojas de usuario ni
de E/S. Los buffers permanecen en cuarentena. Esto suma 81 B de NASM
sin ampliar la RAM reservada. Otros 55 B impiden emitir el permiso
de reset si falta la capacidad PCIe o quedan transacciones pendientes.
Ambas sondas cierran con el recibo 64 sin entregar un segundo marco.
El drenaje de escrituras en metal sigue pendiente.

Las [esperas de recepcion y espacio](Doc/Dispositivos/ENTRADA-IPC.md#dos-esperas-y-cuotas)
tienen plazos HPET independientes de 50 ms. Vencer la espera de espacio
devuelve -5. El driver vuelve a esperar sin duplicar el envio. Una
tanda admite 64 palabras aceptadas. La sonda de cuota comprobo dos
rechazos -7 consecutivos y otros cinco mensajes despues de dormir.

Si cae el driver con el lector interrumpido, se restauran los registros,
pila y FX del lector.
Si la palabra seguia pendiente, se descarta una sola vez al revocar.
El banco comprueba por separado el inicio del lector despues de perder
al primer emisor, el descarte con buzon lleno y el regreso desde IRQ.

El ELF de bus raiz arranco sin recompilar al cambiar xHCI de 00:05.0 a
00:06.0, la linea de IRQ10 a IRQ11, el BAR de 0xc000000000 a 0x800000000
y AMD-Vi de 00:02.0 a 00:03.0. El [inventario](Doc/Metal/INVENTARIO-ACPI.md)
exige que IVRS cubra el identificador PCI que usa la tabla de DMA.
Antes de abrir DMA el perfil exige cabeceras PCI tipo 0 y un solo
xHCI de la clase y modelo admitidos. Rechaza un segundo fabricante,
un puente vacio y un segundo controlador detras de un puente aunque
el primer xHCI este en el bus raiz. Es un limite del perfil Q35.

### Puente PCIe y aislamiento

El [perfil con puente](Reports/input-bridge.json) supera 66 casos en
QEMU. La imagen admite un grupo de una
sola funcion. El puerto cambia de 00:05.0 a 00:06.0 y el xHCI permanece
en 01:00.0. El identificador completo vale 256. Cada una de las dos
descripciones IVHD de IVRS cubre hasta 511. Para representar todo el
rango hacen falta 512 entradas de 32 B. Se reservan cuatro paginas de
tabla en este perfil. Una apunta a la PT de E/S y las otras 511 quedan
sin permisos. El banco coteja la tabla completa con la RAM de QEMU.

El [filtro de grupo](Doc/Metal/INVENTARIO-ACPI.md#grupo-exclusivo-en-q35)
detiene la entrega si falta el puerto, hay otro puerto o aparece una
funcion hermana. Se exige cero actividad de dominio en esos rechazos.
El recorrido se paga al arrancar. WAIT e INVOKE conservan su contrato.
El perfil raiz no incorpora el recorrido secundario ni las tres paginas.

En el [inventario del anfitrion](Doc/Metal/INVENTARIO-ACPI.md#contraste-con-el-anfitrion-ryzen)
los dos controladores USB estan tras puentes. Sus indices PCI requieren
al menos 87 paginas (348 KiB) para una tabla lineal conjunta del formato
actual. El firmware anuncia ocho segmentos. El [modelo de memoria](Doc/Metal/INVENTARIO-ACPI.md#capacidad-de-la-tabla-en-ryzen)
para esos dos indices baja a 144 KiB, 204 KiB menos. En la
[sonda separada](Reports/ryzen.json) ese coste cubre tambien el resto
del inventario presente y los origenes especiales. Las imagenes USB de
Q35 conservan su propio limite y siguen bloqueadas para metal.
La sonda USB aislada conserva su configuracion original para regresion.

El [planificador](kernel/input/schedule.inc) usa turnos xAPIC nominales
de 6,25 ms y HPET como referencia y respaldo. En la prueba de carga de
CPU se observaron cinco relevos del driver y tres del lector en raiz,
cuatro y dos con puente. Con la alarma local enmascarada, HPET sostuvo el relevo en las
dos direcciones. Se comprobo que solo se puede cancelar el WAIT vigente
con el permiso de control. En los dos controles de frontera se inyecto
una lectura igual y otra posterior al plazo. En ambos gano el plazo.
El permiso de envio por si solo no permite cancelar.

| Recurso o medida | Resultado del perfil integrado de bus raiz |
|---|---|
| NASM RX y datos de Ring 0 | 7900 de 8192 B de codigo. El bloque critico usa 3983 de 4096 B. Datos de 56 KiB. Antes de la TSS hay 82 B de IPC, 6 B de alineacion y 8 B de recibo. Quedan 48 B al final de la pagina de estado |
| Rust en Ring 3 | 6440 B de driver y 1032 B de lector. Reserva total de usuario de 28 KiB con pilas y dos marcos DMA |
| ELF y reserva total | 58184 B en disco, 92 KiB en RAM incluidas las dos paginas RX de Ring 0 |
| Margen del kernel | 292 B de codigo, incluidos 113 B criticos. Se mantienen las dos llamadas WAIT e INVOKE |

El ELF con [puente](kernel/input/bridge-sites.json) mide 70648 B en
disco. En RAM reserva 104 KiB. Ring 0 ocupa 68 KiB de datos mas dos
paginas RX con 8169 B de codigo. Quedan 21 B criticos y 2 auxiliares.
En el estado caben el selector y la ventana del puerto con 40 B libres.
Los clientes Rust conservan las mismas huellas y los mismos 28 KiB.

Frente a c42ab83 el perfil raiz recupero 224 B de NASM. El [desglose por
modulo](Doc/Dispositivos/ENTRADA-IPC.md#coste-de-la-compactacion) incluye el coste
del filtro PCI. Las paginas reservadas y los dos clientes Rust mantienen
su tamano. El ahorro de codigo no implica un ahorro medido de CPU.

Cada prueba de resistencia mezcla 1024 ciclos de teclado y mouse.
Las columnas de IPC incluyen el arranque y las maniobras previas a la
carga. CPU y reloj corresponden solo al tramo de carga.

| Perfil | Prueba y semilla | Palabras IPC recibidas de las enviadas | CPU de QEMU / reloj | p50 / p99 del ciclo |
|---|---|---:|---:|---:|
| Raiz | Persistente 0x5842 | 2576 de 2576 | 5,2969 / 15,0732 s | 13,67 / 23,80 ms |
| Puente | Persistente 0x5842 | 2576 de 2576 | 5,5781 / 14,8719 s | 13,38 / 23,52 ms |
| Raiz | Tras agotar la cuota de CPU del driver 0x5843 | 2559 de 2559 | 5,2188 / 15,5738 s | 12,75 / 28,55 ms |
| Puente | Tras agotar la cuota de CPU del driver 0x5843 | 2559 de 2559 | 5,4375 / 15,2357 s | 13,97 / 26,61 ms |
| Raiz | Tras #GP con PCI reubicado 0x5844 | 2592 de 2592 | 4,3125 / 15,2449 s | 13,01 / 22,36 ms |
| Puente | Tras #GP con PCI reubicado 0x5844 | 2592 de 2592 | 4,9531 / 14,1763 s | 13,46 / 25,01 ms |
| Raiz | Tras #UD del lector 0x5845 | 2585 de 2585 | 4,9844 / 15,5183 s | 14,02 / 24,06 ms |
| Puente | Tras #UD del lector 0x5845 | 2585 de 2585 | 5,3125 / 14,3021 s | 13,50 / 25,13 ms |

Al inicio y al final de cada prueba se contaron 7 hojas de usuario, una
DMA, 4 handles, una espera y cero pendientes. Se recibieron las 10312
palabras aceptadas por perfil. Hubo 10308 coincidencias de espera de
recepcion y espacio en raiz y 10307 con puente. Los dos reinicios del driver con lector vivo agregaron cuatro
liberaciones locales. Al reemplazar al lector, cinco palabras ya
consumidas quedaron en la sesion retirada. El diario nuevo empieza con
una marca local. El revisor contrasta cada diario final por separado.

El ciclo incluye QMP, USB emulado y observacion del diario. La latencia
propia del IPC queda sin medir. Ambos bancos corrieron en paralelo.
Los tiempos dependen de la carga del anfitrion. En reposo los casos
persistentes registraron 36 ticks en raiz y 35 con puente en 219 ms.
Las ocho muestras de CPU de QEMU dieron entre 0 y 0,0157 s en 218 a 219 ms. Un cero a esta resolucion no
demuestra consumo nulo. Vatios y temperatura sin medicion.

El [revisor](tools/input/input_review.py) recompila, coteja huellas y reconstruye
los cuatro diarios desde las semillas. Repetir el banco para obtener
evidencia nueva. Ninguno de estos comandos promueve el perfil a metal.

```powershell
python -B -m tools input_bench --record
python -B -m tools input_review
python -B -m tools input_bench --bridge --record
python -B -m tools input_review --bridge
```

## Semaforos por carril

| Carril | Estado y alcance |
|---|---|
| Critico | Verde en Q35 para las dos configuraciones de ACPI, PCI, INTx y DMA, WAIT y retirada terminal. Rojo para entregar hardware fisico. |
| Fallos de B | Verde en WHPX para las siete excepciones por RSP0 durante WAIT. En TCG, cinco verdes y dos amarillas (#AC y #XM). El caso #PF usa IST1 y se prueba aparte en TCG. |
| Integracion | Verde en Q35 para reconexion, recuperacion de xHCI y un reinicio con lector en WAIT, interrumpido o sin iniciar. Verde para una sesion limpia tras perder el lector activo. Amarillo para hubs y supervisor general. |
| Recursos | Verde para limites de RAM y codigo. Amarillo para CPU por modulo, potencia y temperatura. |

## Camino al congelado

**Ring 0 sigue abierto.** El perfil de entrada resuelve el conflicto de
la pila B con la cola AMD-Vi mediante [tres marcos de usuario adicionales](kernel/memory/CONTRACT.md).
El planificador xAPIC comparte la segunda pagina RX con el inventario
y las interrupciones. El [banco de plataforma](Doc/Arquitectura/PLATAFORMA.md)
conserva sus pruebas independientes. Entrada exige un BSP y una unidad
AMD-Vi. Se prueban el bus raiz y, en otra imagen, un puente concreto.

**Integracion comprobada en QEMU.** La [variante unificada](Doc/Arquitectura/UNIFICADO.md)
comparte el reloj, las tablas, el retorno y la retirada. Cada trabajador
recibe una pagina de lectura y una pila propia. Al cerrar la sesion se
retiran los prestamos y se borran cuatro marcos. La memoria DMA sigue
su protocolo separado de cuarentena e invalidacion.

| Medida | Puente de referencia | Puente con servicios |
|---|---:|---:|
| Codigo NASM | 8169 B | 8164 B |
| Bloque critico | 4075 B | 4090 B |
| Datos Ring 0 | 68 KiB | 68 KiB |
| Ring 3, incluido DMA | 28 KiB | 44 KiB |
| RAM total con paginas RX | 104 KiB | 120 KiB |

En 1024 ciclos de la prueba persistent se registraron 5.0782 s de CPU
del proceso QEMU en 15.8124 s de reloj del anfitrion. La medida incluye
emulacion y observacion. Vatios y temperatura siguen sin medir.
Repetir con `python -B -m tools unified_bench`. Revisar el informe
con `python -B -m tools unified_bench --review`. El ELF de QEMU usa
la marca K por el puerto de depuracion. Sin instalacion en metal.

[Linea de llegada de Ring 0 v0.1 a v1.0](Doc/Arquitectura/CIERRE-V1.md).

**Siguiente paso para el cierre.** Ninguno de los dos controladores del
inventario tiene aislamiento individual demostrado. Buscar una ruta
exclusiva o acreditar la separacion interna del silicio y la cobertura
de RID y alias. Antes de operar el grupo completo hay que controlar los
cinco miembros, retirar sus permisos y demostrar drenaje. Siguen
pendientes el remapeo, entrega y retirada de IRQ en la placa.

| Orden de integracion | Evidencia disponible | Condicion que falta |
|---|---|---|
| 1. Contextos y plazos | Preempcion entre driver y lector, respaldo HPET, cancelacion por permiso y epoca antes del plazo y rechazo al vencer | Validar que futuros consumidores de Ring 3 suelten la entrada al cambiar la sesion del lector |
| 2. IPC y memoria | Entrada con dos esperas y cuota de 64 envios. Servicios con dos canales, prestamos revocables y reciclaje de cuatro marcos | Comparar latencia del buzon y entrega directa con la misma carga y controles |
| 3. Entrada | Recuperacion tras #GP, #PF o bloqueo con xHCI activo. Cierre al fallar el reset, faltar el recibo AMD-Vi o agotar la segunda instancia | Acreditar drenaje fisico y definir la politica general del supervisor Rust |
| 4. Plataforma y resistencia | Dos imagenes Q35, 4096 ciclos por imagen con cuatro semillas. Sonda Ryzen separada con tablas y rutas candidatas | Resolver aislamiento, alias y entrega de IRQ en el destino |
| 5. Metal y cierre | Ocho marcas, inventario PCI y tablas privadas de USB B en metal | En una fase posterior probar el perfil integrado en Ryzen, registrar equipo y resultados y fijar ABI y commit |

La tabla siguiente detalla las pruebas de salida. Repetir las regresiones
afectadas tras cada cambio. El escritorio y la GPU quedan fuera del cierre.

| Orden y regla | Cambio previsto | Prueba de salida |
|---|---|---|
| 01. Fallos | Distinguir CPL3 de CPL0 y terminar solo el contexto culpable cuando sea recuperable. Preservar diagnostico y pilas de emergencia. | Provocar un fallo de B durante WAIT de A. A recibe cancelacion, conserva sus registros y completa otra operacion. Un fallo fatal del kernel queda registrado y detenido. |
| 02. Vida de los handles | Acotar concesiones por contexto y objeto. Retirar derechos, cancelar esperas y separar instancias por generacion. | Probar propietario ajeno, cupo agotado, revocacion en curso, reutilizacion y fin de generacion. Un token viejo nunca revive tras reiniciar. |
| 03. Memoria | Inventariar marcos, separar espacios de usuario, limitar prestamos, mantener W^X y guardas. Retirar traducciones y limpiar antes de reasignar. | Dos clientes usan la misma direccion virtual sin leer datos ajenos. Probar falta de memoria, desbordamiento, doble liberacion y pagina retirada. DMA no confirmado queda en cuarentena. |
| 04. Tiempo y planificador | Dar a cada contexto un turno acotado. Arbitrar despertares, plazos y cancelacion. Dormir en reposo. | Incluso si B no coopera, A progresa. Probar senal antes, durante y despues del plazo, IRQ ajena y espera sin actividad. |
| 05. IPC | Crear un canal de datos de una palabra con dos extremos de permisos separados, capacidad fija y espera acotada. | Dos clientes Rust intercambian eventos ordenados. Probar saturacion, retirada y reanudacion sin duplicados ni despertares perdidos. |
| 06. Recuperacion | Reiniciar el proceso completo desde una imagen verificada, con estado limpio y permisos nuevos. | Hacer caer el servicio con una tecla o boton pulsado. El consumidor libera su estado, sigue activo y acepta la instancia nueva. |
| 07. Integracion USB e IPC | Hacer coexistir xHCI y un consumidor CPL3 con pilas, tablas y plazos compatibles. Detectar interrupciones perdidas. | Probar entrada, desconexion, reconexion, linea silenciosa con trabajo pendiente, controlador averiado y proceso perdido en una misma ejecucion. |
| 08. Plataforma | Sustituir supuestos de Q35 por inventario y comprobaciones del equipo. | Rechazar datos ausentes, solapados o incompatibles antes de conceder MMIO, IRQ o DMA. |
| 09. Resistencia | Repetir cargas largas, errores, saturacion y reinicios con semillas registradas. | Comparar contadores iniciales y finales de marcos, handles, colas y contextos. Explicar toda reserva persistente y comprobar progreso bajo carga. |
| 10. Metal y cierre | Repetir los casos aplicables en el Ryzen 5 5600X y conservar evidencia independiente. | Relacionar cada caso con su imagen, resultado, maquina y commit. Revisar los limites y cerrar solo el perfil demostrado. |

### Reglas para fallos y contextos

- Cubrir en CPL3 division por cero (#DE), instruccion invalida (#UD),
  privilegios (#GP), paginas (#PF), pila (#SS), alineacion (#AC) y
  excepciones numericas (#MF y #XM) cuando el perfil las habilite.
  Comprobar el marco correcto con o sin codigo de error. #DF conserva
  la pila IST2 y la ruta de emergencia. Registrar tambien el fallo al
  construir un marco de retorno. El banco actual usa #UD terminal en
  la sonda de autoridad. En el [banco de fallos de B](kernel/fault/CONTRACT.md),
  A conserva su marco y prosigue tras #PF, #UD, #GP, #DE, #SS y #MF.
  Para #AC y #XM, TCG alcanza el UD2 de control y se marca amarillo.
  WHPX entrega ambos vectores esperados. Entrada ya recupera al driver
  fuera de WAIT. Servicios reinicia una plantilla fija. Queda pendiente
  admitir procesos generales.
- El planificador propuesto mueve un contexto de `CREATED` a `READY` y
  despues a `RUNNING`. Al agotar turno vuelve a `READY`. Una espera lo
  lleva a `WAITING` hasta evento, plazo o cancelacion. Tras un fallo,
  `FAULTED -> REVOKED -> DESTROYED` exige retirar recursos antes de
  reciclar la instancia. Verificar registros generales, estado FX,
  pila, permisos y marco de retorno en cada relevo.
- Mantener [plazos y fuente de tiempo](kernel/time/CONTRACT.md)
  explicitos. En el banco PIT solo B admite IRQ0 durante la espera de A. El perfil
  USB aislado duerme en IRQ10 sin temporizador de rescate. Una pausa sin teclas
  es normal. La recuperacion debe distinguir reposo de trabajo atascado.

### Reglas para permisos y recuperacion

1. La aplicacion solicita acceso a un servicio de politica en Ring 3.
   El HOST declara requisitos. Ring 0 impone la concesion comprobada.
   Nadie obtiene acceso por nombre, parentesco, orden de arranque o rol.
2. Limitar objetos, esperas y memoria por contexto. Si se admite
   delegacion, exigir derecho explicito, destinatario y subconjunto de
   derechos. Revocar tambien los derivados. Mantenerla desactivada hasta
   probar el ciclo completo. El primer canal puede usar permisos fijos.
3. Cerrar admision, invalidar la generacion anterior y resolver las
   esperas. Al agotar generaciones retirar el slot. Antes de reutilizar
   memoria de un dispositivo, retirar MMIO, IRQ y DMA y comprobar el
   drenaje y la invalidacion. Si falla, aislar los marcos y denegar el
   reinicio que dependa de ellos.
4. El consumidor conserva el estado de cada fuente. Si desaparece el
   emisor, genera las liberaciones pendientes aunque el driver ya no
   pueda enviarlas. Acotar intentos de reinicio y exponer el fallo al
   servicio supervisor de Ring 3. Probar tambien su falta de respuesta.

## IPC para el escritorio

IPC es comunicacion entre procesos. El banco de entrada lleva
una tecla desde el servicio Rust hasta otro proceso. Este recibe un
evento y carece de acceso al controlador, a sus interrupciones y a su
memoria DMA. El protocolo HID, el foco de ventana y los permisos de cada
aplicacion pertenecen a servicios de Ring 3.

```text
Ring 3    driver Rust    INVOKE(tx, SEND, evento)
                                |
Ring 0    valida tx      [ una palabra de 64 bits ]    valida rx
                                          |
Ring 3    consumidor             WAIT(rx, plazo) -> evento
```

**[IPC de entrada en Q35](Doc/Dispositivos/ENTRADA-IPC.md).** El servicio envia con
`INVOKE(1)`, comprueba que otro envio no pisa el buzon y usa `WAIT(0)`
para esperar espacio. Ambos extremos pueden consultar o esperar 50 ms.
Si se retira el emisor, el lector libera el estado de entrada. Recibir
el numero de un handle como dato deja intactos los permisos del lector.

El [contrato general de IPC](Doc/Ring3/IPC.md) conserva las dos llamadas. Los
plazos configurables y la entrega directa siguen como objetivos de diseno.

| Decision | Beneficio | Condicion para mantenerla |
|---|---|---|
| Un emisor, un receptor y una palabra pendiente | Trabajo acotado, sin asignar memoria por mensaje ni leer punteros de usuario | Si esta lleno, devolver presion al emisor sin pisar datos. El emisor puede dormir hasta que haya sitio. |
| Entrega por registros a un receptor ya dormido | Evitar otra llamada para recoger el dato | Comprobar permisos y vigencia en ambas rutas. El cambio inmediato de contexto respeta el turno y el plazo. |
| Lotes en Ring 3 para flujos grandes, en una fase posterior | Amortizar notificaciones para audio o video | Medir primero. Autorizar solo paginas concretas, separar escritores y validar limites y vida de la cesion. |
| Una respuesta usa un segundo canal si hace falta | Evitar conceder envio a quien solo necesita recibir | Aplicar cuotas, plazos y retirada independientes a ambos sentidos. |

**Objetivo de rendimiento.** Minimizar latencia de entrada, CPU por
mensaje y memoria por canal sin relajar la comprobacion de autoridad.
Comparar entrega en cola y a receptor dormido con la misma carga. Medir
ida y vuelta, p50, p95, p99, maximo, mensajes por segundo, cambios de
contexto, esperas, rechazos por saturacion y progreso del cliente mas
lento. Registrar reposo, rafagas y receptor bloqueado. Una mejora que
pierda eventos admitidos o impida avanzar a otro cliente queda bloqueada.
Todavia no hay medidas de IPC general ni garantia de rendimiento maximo.

## FAT32 y UEFI

### Sonda PCI para el Ryzen

El [procedimiento de prueba](Doc/Metal/PRUEBA-PCI.md) usa un medio FAT32
separado con el cargador en la ruta UEFI extraible. El banco
`python -B -m tools metal_bench` deja un paquete verificado
`BMO-X2_R-PCI.zip` en la carpeta que imprime. La fase 09 confirma
que se termino de leer el inventario. Ninguna fase habilita DMA o IRQ.

![Inventario PCI del Ryzen](Reports/metal-e8fa91a.png)

Para la nueva sonda ejecutar `python -B -m tools usb_b_bench`. Se crea
`BMO-X2_R-USB-B.zip` para un medio de prueba separado. Consultar la
[guia de las mascaras por funcion](Doc/Metal/USB-B.md). Los dos diagnosticos
muestran fase 09 al terminar. Solo el nuevo muestra `PAG DTE OFF`.

### Diagnostico BMO-X2 junto a otra instalacion

La sonda USB B sustituye solo entry.elf. El ensayo
`python -B -m tools usb_b_bench --local` reproduce esa carpeta en
QEMU y verifica cargador, configuracion, ELF y panel. Al arrancar
en Ryzen, fotografiar el panel completo incluso si falta la fase 09.
La prueba de ocho marcas descrita mas abajo corresponde al ELF anterior
al inventario PCI.

La opcion del firmware `BMO-X2_R` conserva su ruta `\EFI\BMO-X2\BOOTX64.EFI`.
La carpeta contiene solo ese cargador, `limine.conf` y `entry.elf`. La
[configuracion local](kernel/boot/diagnostic.conf) elige el unico ELF
con `timeout: 0` y `quiet: yes`. Limine sigue entregando la maquina.
El ensayo no cambia el orden UEFI, la etiqueta FAT32 ni otras entradas.

![Ocho marcas de la sonda en QEMU](Reports/diagnostic.png)

Contar los bloques turquesa de izquierda a derecha. **Ocho y parada**
es el resultado esperado. El ultimo corresponde a un acceso prohibido
que provoco la excepcion prevista. La pantalla permanece fija.

| Marca | Ultima comprobacion alcanzada |
|---:|---|
| 1 | Entrega y primera escritura en el framebuffer |
| 2 | Pila BSP en su extremo y franja de pantalla validada |
| 3 | Escritura con CR3 propio |
| 4 | GDT, IDT, TSS y estado inicial FX |
| 5 | Cliente Rust CPL3 de vuelta en la puerta de espera larga |
| 6 | Handle local reciclado con solo WAIT y evento borrado |
| 7 | Espera corta vencida por TSC, sin habilitar IRQ |
| 8 | Lectura del kernel desde CPL3 rechazada por #PF en IST1 |

La [foto del equipo](Reports/metal-677ffd5.png) muestra los ocho bloques.
Tras el arranque se cotejaron los tres archivos con `677ffd5`. El alcance
en metal es visual. El [banco QEMU](Reports/diagnostic.json) verifica
tambien 16 respuestas y 3584 entradas de paginacion. Sin HHDM se ve una
marca. Con las 19 escrituras PIC/PIT sustituidas por trampas se ven ocho. Ver
[interpretacion, costes y limites](Doc/Arquitectura/ARRANQUE-UEFI.md#ocho-marcas).

**Coste del diagnostico**. El ELF ocupa 42128 B. Ring 0 conserva 3900 B
de codigo y el presupuesto de 56 KiB de datos. La sonda sustituye 1078 B
ya existentes y usa 88 B libres del estado. En QEMU toma prestadas 19
paginas de pantalla y escribe 36 KiB en total. El informe distingue tiempo
del proceso QEMU y ticks del invitado. Vatios y temperatura sin medir.
No hay driver grafico, USB fisico, escritorio ni reinicio automatico.

La [cuenta del ELF](Reports/boot-cost.json) asigna cada byte a un
intervalo. De los 3900 B RX, 332 B son relleno HLT cobrado al perfil.
Los 3568 B restantes contienen 843 instrucciones estaticas. Quedan
196 B hasta el limite critico. No usar el relleno como presupuesto libre.

El [inventario en el anfitrion](Reports/acpi-host.json) identifica dos
IOAPIC y una ruta declarada de IRQ0 a GSI 2. Esa referencia no configura
el equipo. El mapa fijo de Q35 sigue bloqueado en metal.

Para reproducirlo, pasar al [ensayo](tools/boot/diagnostic.py) el directorio
de la primera corrida de wake.py que imprime el checkpoint. Ver
[preparacion y limites](Doc/Arquitectura/ARRANQUE-UEFI.md#diagnostico-independiente).

### Perfil de plataforma ACPI y xAPIC

**Verde en QEMU, pendiente en metal.** Este ELF independiente descubre
RSDP, XSDT, MADT, FADT y HPET al arrancar. Los dos clientes Rust comparten
codigo RX. Usan tablas finales y pilas distintas para las mismas direcciones
virtuales. B recibe -2 al presentar el handle vigente de A. Su lectura de la
copia privada de A provoca #PF. Ring 0 retira B y restaura el contexto de A.
El banco comprueba ambas pilas, XMM0 y 4096 entradas de paginacion.
El primer cambio ocurre en INVOKE.

**Preempcion en QEMU.** Tras cancelar la alarma, Ring 0 limpia la pila
del segundo espacio y arranca B2 sin handles. A realiza un calculo de
16777216 pasos. B2 nunca llama al kernel. El temporizador local interrumpe
a cada uno con un turno nominal de 6,25 ms. El planificador alterna los
dos espacios hasta que A vuelve a WAIT. Comprobamos el resultado de A,
el progreso de B2, los marcos de interrupcion y la separacion de XMM0.
La prueba de limite corta el ensayo sin entregar eventos. Una variante
enmascara la IRQ de turno y usa el HPET para recuperar la CPU.

Antes de repartir turnos, A devuelve la copia de MADT y solicita una alarma.
El BSP duerme con `STI / HLT / CLI` durante tres muestras de calibracion contra el reloj PM de ACPI.
El cliente cancela la alarma, recoge una sola cancelacion y comprueba
que el token antiguo ya no sirve. El nuevo WAIT entrega un solo evento al
alcanzar 100 ms. Si llega antes la IRQ, el BSP rearma y vuelve a dormir.
El segundo temporizador HPET puede despertarlo si la IRQ del APIC se
pierde. Se descarta cada muestra perdida y se reintenta una vez. Si falla
de nuevo, se para sin entregar eventos. No se habilitan USB ni DMA.

| Escenario en QEMU | Relevos por turno | Espera observada | Rearmes | Eventos entregados |
|---|---:|---:|---:|---:|
| Una CPU, fallo de B2 | 10 | 101,711 ms | 1 | 1 |
| B2 en bucle durante WAIT | 12 | 101,976 ms | 1 | 1 |
| B2 en bucle y rescate por HPET | 10 | 111,830 ms | 0 | 1 |
| Dos CPU anunciadas | 12 | 100,621 ms | 1 | 1 |
| Turnos por HPET sin la IRQ local | 12 | 104,556 ms | 1 | 1 |
| Primera IRQ de espera adelantada | 10 | 102,499 ms | 2 | 1 |
| IRQ local de WAIT suprimida | 12 | 113,179 ms | 0 | 1 |
| Primer intento perdido en cada muestra | 10 | 101,806 ms | 1 | 1 |

Tiempos de WAIT de una corrida de [19 casos](Reports/platform.json).
El contador PM mide desde el inicio de la espera, sin la calibracion.
El monitor observo HLT con IF activo. En Q35 se exige HPET con MSI.
Sin esa capacidad se rechaza la alarma. Los dos temporizadores dependen
de la entrega del APIC. Perder ambas rutas sigue sin cobertura.

**WAIT con A bloqueado.** Tras consumir el derecho, A cede la CPU
a B2 con la alarma armada. El banco compara un fallo de pagina previsto
con un bucle sin llamadas y con el mismo bucle sin IRQ local. En los tres
casos A recupera su estado y recibe un solo evento tras el plazo.
En este banco separado quedan pendientes otros fallos, varios eventos
concurrentes y reciclaje general de handles. La cancelacion entre procesos
tiene evidencia en el [perfil integrado](Doc/Dispositivos/ENTRADA-IPC.md).
La recuperacion medida cubre el reloj del BSP.
Las interrupciones de USB requieren pruebas propias.

![Seis marcas del perfil de plataforma en QEMU](Reports/platform.png)

Una marca turquesa y cinco verdes identifican este perfil. Las ocho
marcas de `677ffd5` pertenecen al diagnostico anterior y se conservan
en la instalacion fisica. La [prueba](Reports/platform.json) verifica el
mismo ELF con una y dos CPU anunciadas. Solo ejecuta un BSP. El codigo
NASM ocupa 6469 B, con 3847 B en la pagina critica. Ring 0 conserva los
56 KiB de datos autorizados. Rust ocupa 2352 B y dos pilas de 4 KiB.
El [planificador](kernel/platform/schedule.inc) ocupa 811 B de codigo.
En la pagina de estado quedaban 2304 B libres. Se aprovechan 868 B
para los turnos y otros 4 B para la espera con B2. Quedan 1432 B libres
dentro de esa pagina. No se reservaron paginas adicionales.
La reserva de la imagen es de 76 KiB. No se midieron vatios ni grados.
No sumar reservas de perfiles excluyentes.

Para reproducir y preparar solo la carpeta local, ejecutar
`python -B -m tools platform_bench --record`. Ver [leyenda, costes,
controles y limites](Doc/Arquitectura/PLATAFORMA.md#perfil-de-arranque-independiente).

### Disposicion del banco habitual

**FAT32 sirve para alojar el arranque UEFI.** Que un volumen indique
FAT32 no confirma su particion, que el firmware lo reconozca o que
acepte la imagen EFI. Para un medio extraible x86-64, el banco reproduce
la ruta predeterminada del cargador. Ver la especificacion UEFI sobre
[sistemas de archivos](https://uefi.org/specs/UEFI/2.11/13_Protocols_Media_Access.html)
y [arranque de medios extraibles, apartado 3.5.1.1](https://uefi.org/sites/default/files/resources/UEFI_Spec_Final_2.11.pdf#page=169).

```text
/
|-- EFI/BOOT/BOOTX64.EFI    Limine x86-64 verificado
|-- limine.conf             Configuracion de ORQUESTADOR
`-- entry.elf               Imagen del caso elegido
```

[wake.py](tools/boot/wake.py) presenta un directorio como volumen FAT virtual
a QEMU. El firmware carga Limine y [limine.conf](kernel/boot/limine.conf)
selecciona `boot():/entry.elf`. La lectura inicial no requiere un driver
FAT32 en el kernel. Para acceder a archivos despues de la entrega se
necesitaran servicios de almacenamiento y sistema de archivos en Ring 3.

Antes de preparar un medio fisico, identificar la unidad y su esquema,
preservar el contenido y comprobar la politica de arranque del firmware
y las huellas de los tres archivos. Usar un medio de prueba separado.
La primera sonda fisica debe limitarse a entrada y diagnostico sin DMA
de dispositivo. La marca visible acredita solo que se alcanzo ese punto.
La imagen normal del banco provoca #UD a proposito.

**Rojo en metal para todos los perfiles USB de Q35.** Antes de entregar un
dispositivo, identificar ACPI, MADT, IVRS, dispositivos y alias PCI/PCIe,
rangos MMIO, grupos de aislamiento AMD-Vi y rutas de interrupcion
APIC/IOAPIC. Validar reloj, capacidades de CPU, permisos de memoria,
invalidaciones y drenaje DMA. Separar el analisis de tablas en el
cargador o Ring 3 de las comprobaciones privilegiadas de Ring 0.
Si falta evidencia de aislamiento, el dispositivo queda sin conceder.

## Cierre del perfil v1

**Rojo para congelar en el Ryzen.** El [informe de cierre](Reports/closure.json)
fija la huella del candidato Q35 y sus contratos. Al repetir en QEMU con
seis nucleos y dos hilos por nucleo, el mismo ELF rechazo la MADT
con KA! antes de escribir en AMD-Vi. Reproducir este control con
`python -B tools/closure.py --record`. La revision distingue
entre evidencia correcta y autorizacion para congelar. Ejecutar
`python -B tools/closure.py --require-frozen` como control de publicacion.
El codigo de salida 2 indica que faltan pruebas. Cotejar los informes con
`review_ring0.py` antes de evaluar el cierre.

| Condicion | Resultado en esta revision |
|---|---|
| CPU de arranque | La MADT del Ryzen habilita 12 procesadores. El banco v1 rechaza mas de uno. La variante parked admite los doce en Q35 con once aparcados. Falta probar esa entrega en metal |
| Grupo PCI | Los dos xHCI fisicos estan en ramas compartidas. Falta acreditar aislamiento o custodia completa |
| Identificadores y DTE | El puerto Q35 cubre 256..511. Ryzen necesita 768 y 11011 ademas del resto de la unidad |
| DMA | Las tablas fisicas se prepararon en privado. Faltan activacion protegida, retirada y drenaje antes de reutilizar memoria |
| Interrupciones | Ambas rutas fisicas estaban enmascaradas. Faltan entrega y retirada observadas |
| Perfil en metal | Las fotos son de diagnosticos. Falta ejecutar los casos del perfil integrado destinado a la placa |

Como estimacion, conservar los 52 KiB restantes de unified y sustituir
sus 16 KiB de DTE por los 144 KiB de la sonda sumaria 196 KiB de datos.
Esta cifra no autoriza crecer ni demuestra cobertura completa. Faltan
alias, remapeo y recursos definitivos. El limite de 176 KiB de usb_b
sigue reservado a la preparacion privada de ese diagnostico.

Ejecutar `python -B tools/review_ring0.py` para cotejar el manifiesto,
los informes de arranque, plataforma, entrada, servicios y el modelo de
tablas del Ryzen. La revision reconstruye los ELF de plataforma, entrada
y servicios sin arrancar QEMU. [Repetir los casos de servicios](Doc/Ring3/SERVICIOS.md#evidencia-reproducible)
si cambian sus bytes. El resultado del comando solo acredita los datos
que revisa. La prueba fisica del diagnostico de ocho marcas queda aparte.

- Aplicar [Rule-RING0](Doc/Rule-RING0.md#5-criterio-de-congelado),
  [INVOKE](Doc/INVOKE.md) y [semaforos](Doc/SEMAFOROS.md). Cada cambio
  identifica consumidor, dueno, escrituras, coste, beneficio, fallo
  evitado y prueba adversa. Mantener modulos por responsabilidad y el
  umbral de 1000 lineas con excepcion individual justificada.
- El banco general de 3900 B deja 4292 B de codigo y 196 B criticos.
  En plataforma quedan 1723 B de codigo, incluidos 249 B criticos.
  En entrada integrada raiz quedan 292 B de codigo, incluidos 113 B criticos.
  Plataforma y USB de bus raiz ocupan 56 de 56 KiB de datos de Ring 0.
  El puente input_bridge usa 68 de 68 KiB y deja 23 B de codigo, 21 criticos.
  Su variante unified conserva el presupuesto y deja 28 B, 6 criticos.
  Servicios ocupa 4773 B de codigo, incluidos 3048 B criticos. Reserva
  48 KiB de datos del kernel y 28 KiB de usuario. Con las dos paginas RX
  son 84 KiB. [Medicion de CPU y limites](Doc/Ring3/SERVICIOS.md#coste).
  Estos margenes no se suman. Medir el nuevo mapa,
  incluyendo alineacion, antes de proponer cambios de presupuesto.
- Registrar huellas y versiones, resultados de host y QEMU, casos
  fisicos, recuperacion y consumo por perfil. Separar CPU del emulador
  de CPU en metal. Medir vatios, julios y temperatura con sensores
  cuando existan. Anotar lo desconocido y repetir las pruebas afectadas
  si cambia el binario. Cerrar juntos commit, ABI, recursos y evidencia.
- **Fuera del primer perfil propuesto** quedan SMP, AVX/AVX2, hubs USB
  generales, GPU, audio, red, archivos, compatibilidad de aplicaciones y
  escritorio completo. SMP y estado extendido requieren perfiles de CPU
  propios. Los servicios y la interfaz se desarrollan en Ring 3. El
  HOST Rust de aplicaciones preparara artefactos y adaptadores para C,
  C++ y Rust segun los [perfiles de compilacion](Doc/REGLAS.md).

## HOST, PROTON-X y CASA en Rust

**Estado de Remastered: diseno de aplicaciones.** Ya existe el
[HOST v0](tools/host/src/main.rs) para el banco de desarrollo. Las
sondas Rust y el servicio USB de QEMU sirven para validar el kernel.
La admision general de programas, el cargador Win64 y CASA todavia
no forman parte de la imagen. Sus pruebas no condicionan el cierre
de Ring 0 v1.

| Componente futuro | Responsabilidad | Dependencias principales |
|---|---|---|
| [HOST](Doc/Ring3/HOST.md) | Inventariar, validar, enlazar cuando corresponda y empaquetar. Registrar dependencias y permisos solicitados. | Adaptadores de productores, lectores ELF64, COFF y PE32+, perfiles de ABI, verificador independiente. |
| Cargador nativo de Ring 3 | Validar de nuevo el paquete y preparar el inicio del programa o de su runtime. | SDK de Remastered, memoria, contextos y concesiones acotadas. |
| [PROTON-X](Doc/Ring3/PROTON-X-CASA.md) | Preparar la imagen PE32+ x86-64 y resolver DLL, simbolos, relocalizaciones, TLS y entrada. | Lector PE, modulos admitidos, exportaciones de CASA y cargador de Ring 3. |
| CASA | Implementar funciones compatibles con Win64 en Rust, agrupadas por API. | Una interfaz de Plataforma con implementaciones de prueba y de destino. |
| Plataforma de Remastered | Traducir las operaciones permitidas a servicios de Ring 3. | [IPC](Doc/Ring3/IPC.md), handles por instancia, plazos y cuotas. |

```text
Desarrollo    Compiladores -> HOST Rust -> paquete e inventario
                                              |
Ring 3                          Cargador de Remastered
                                  /                \
                        Programa nativo          PE Win64
                             |               PROTON-X + CASA
                             |                     |
                             |                 Plataforma
                             +----------+----------+
                                        |
                             Servicios Rust e IPC
                                        |
                                WAIT / INVOKE
Ring 0                    NASM, aislamiento y autoridad
```

Un EXE que importe `MessageBoxW` necesita una implementacion compatible
en CASA y un canal autorizado hacia la interfaz grafica. Detectar la
importacion en el HOST solo acredita el inventario. El programa nativo
puede usar directamente el SDK. Ambas rutas respetan las
[reglas de Ring 3](Doc/Rule-RING3.md). No existe root, permiso por
identidad ni una puerta especial para Win32.

### VERRANO y la identidad grafica de BMO-X2_R

En el [diseno de VERRANO](Doc/Ring3/VERRANO.md), la API nativa, el formato
`.BSF` (BMO Shader Format) y el driver cooperan en Ring 3. El HOST
prepara las variantes conocidas. En ejecucion la CPU actualiza parametros
y prepara solo lo que falta mientras la GPU procesa lotes ya listos.
Comparar cuadros tardios y latencia con cache fria y caliente.

SPIR-V puede viajar dentro de un BSF. Vulkan es opcional para el SDK
nativo y sirve como ruta de compatibilidad para juegos que lo exijan.
**Steam vive en Ring 3.** Ni el cliente ni sus juegos agregan llamadas,
permisos especiales o lectores de formatos a Ring 0. El servicio GPU
debe validar los lotes y respetar las concesiones de cada sesion.

Estado `diseno`. Las pruebas anteriores de BMO-X y BMO-X2 se conservan
como referencia. Faltan las colas compartidas, el driver AMD y las
mediciones de presentacion en Remastered.

### Orden posterior al congelado

1. Publicar el SDK y probar un cliente nativo con permiso concedido,
   denegado y retirado. Mantener estable el ABI de dos llamadas.
2. Ampliar el HOST por perfiles. Empezar con ELF64 estatico de Rust,
   C y C++ con rustc, GCC y Clang/LLVM. Incorporar objetos de NASM y
   COFF de MSVC o clang-cl con enlace y adaptadores comprobados.
   Evaluar Zig por el formato que emita. Probar PE32+ sin dependencias
   externas antes de abordar aplicaciones Windows.
3. Evaluar un paquete propio (SBEF v2 es una propuesta). Separar la
   version del paquete, la del ABI y la de cada servicio. Rechazar una
   dependencia obligatoria desconocida antes de ejecutar codigo.
4. Validar PROTON-X y CASA con un EXE pequeno, una DLL y una funcion
   ausente. Ampliar bibliotecas, archivos, hilos, ventanas, audio, red
   y graficos por casos reproducibles. Medir por separado CPU y GPU.
5. Construir el escritorio con servicios nativos. Llevar el HOST a
   Ring 3 y despues las herramientas necesarias para reconstruir el
   sistema desde BMO-X2. Demostrar esa autonomia con un arranque de
   la imagen reconstruida y un registro completo de dependencias.

**Coste previsto en Ring 0 por formato, compilador o API: 0 B nuevos.**
La memoria de cada proceso, el estado de sus handles y sus tiempos de
CPU se presupuestan y miden por separado. Si falta un mecanismo
privilegiado comun, se mantiene pendiente el perfil que lo requiere y
se revisa el congelado antes de cambiar el kernel.

Los [resultados anteriores y sus limites](Doc/Ring3/PROTON-X-CASA.md#evidencia-de-referencia)
incluyen la introduccion de Cyberpunk en BMO-X y las pruebas de EXE,
DLL y StarCraft en BMO-X2. Son referencias para elegir pruebas nuevas.

La [revision historica de arranque y HOST](Doc/Arquitectura/ESTRATEGIA-RING0-HOST.md)
conserva la evidencia de los cuatro proyectos de referencia.
