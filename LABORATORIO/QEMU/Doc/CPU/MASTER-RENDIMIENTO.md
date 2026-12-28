# MASTER y rendimiento sostenido sin overclock

**Estado de diseno.** Objetivo para BMO-X2_R en x86-64. Usar los seis
nucleos y los doce hilos del Ryzen 5 5600X cuando haya tareas independientes
y hacerlo mejore el resultado. El 100 % de ocupacion es admisible como
resultado de trabajo util. Por si solo no acredita rendimiento, margen
termico ni estabilidad. Esta propuesta agrega 0 B a la imagen, 0 B de RAM
en destino y ninguna syscall.

## La leccion de BMO-X

La [captura 35](../../../../../BMO/docs/evidencia/35-cyberpunk-logo.png) y el
[registro del 13 de octubre de 2026](../../../../../BMO/docs/metal/METAL_2026-10-13.md#L88)
documentan la intro de Cyberpunk 2077 a las 03:39 en BMO-X. El commit
`6753ad760` del original conserva la captura y el codigo del panel.

- [CPU](../../../../../BMO/Ultra_userspace/services/director/src/scene/lateral.rs#L496)
  marcaba 100 %. El panel restaba de 100 el porcentaje entero de reposo
  del BSP. Menos de 1 % de reposo registrado ya daba 100 %. La ocupacion
  de los otros hilos queda desconocida.
- El panel mostro 50.4 W estimados del paquete en esa muestra. Los
  [60 grados con interrogacion](../../../../../BMO/Ultra_userspace/services/director/src/scene/lateral_gsp.rs#L30)
  eran una lectura probable de la RTX 3060. Faltan temperatura de CPU,
  frecuencia efectiva y motivo de limitacion para evaluar esa sesion.
- De 232 lotes, 228 pasaban las comprobaciones previas. Segun el registro,
  el canal grafico ya estaba caido al primer intento. La 3060 dibujo cero
  lotes y la CPU dibujo el logo. El cuadro 35 tardo 17033 ms en total,
  con 16625 ms de dibujo y 4 ms de presentacion. Es una sola muestra.

Para el futuro panel de Ring 3, separar BSP, ocupacion por hilo y agregado.
VERRANO debe distinguir lotes candidatos, enviados, completados por GPU y
resueltos por CPU, con el motivo de rechazo. Al reproducir este caso
negativo, el panel debe mostrar cero lotes completados por GPU aunque
el 98 % fuera candidato. Esta evidencia pertenece solo al BMO-X original.

| Evidencia original | Que limita o mide | Que queda sin demostrar |
|---|---|---|
| [Trabajador](../../../../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/plat/smp/obrero.rs) y [espera](../../../../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/plat/smp/dormir.rs) | El trabajador comprueba si cambio la ronda antes de dormir. La ruta MWAITX fija un plazo de 100000000 ticks TSC. Hay una ruta alternativa de espera activa. | Ese plazo limita una espera. No fija la temperatura, los vatios ni la ocupacion durante un calculo. |
| [Lector Ryzen](../../../../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/cpu_vendor/ryzen_5_5600x/power.rs) y [contabilidad](../../../../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/cpu/power.rs) | Leen energia estimada del paquete y de un nucleo. Las diferencias entre muestras permiten estimar potencia media. | Los lectores no aplican un tope de potencia. Una muestra no determina el consumo de toda la sesion. |
| [Eficiencia Maestro](../../../../../BMO/docs/maestro/EFICIENCIA_MAESTRO.md) | Reserva voltajes, limites electricos y ventilacion al hardware y al firmware. Propone explicar el gasto y dormir cuando falta trabajo. | Una regla de diseno no confirma los ajustes de BIOS de aquella sesion. |

## Limites que el planificador debe respetar

1. BMO-X2_R distribuye tiempo, memoria y trabajo. No programa voltajes,
   multiplicadores, PBO, Curve Optimizer, PPT, TDC, EDC ni curvas de
   ventilador. Tampoco modifica protecciones para sostener una frecuencia.
   El ajuste automatico del procesador depende, entre otros factores, de
   carga, temperatura, potencia y corriente. Ver
   [Precision Boost 2 de AMD](https://www.amd.com/es/resources/support-articles/faqs/CPU-PB2.html).
2. Un turno acota cuanto puede ejecutar una tarea antes de una decision
   del planificador. Un plazo de servicio limita la sesion. Ninguno es
   un control de temperatura. Al agotarse el turno puede haber otra
   tarea lista y la CPU seguir ocupada.
3. Ante una alerta valida, reducir primero admision de trabajo opcional,
   registrar el motivo y detener la prueba si persiste la alerta o hay
   errores. Con sensores ausentes o datos caducados, marcar el dato
   desconocido y suspender la validacion termica. No inferir grados o
   vatios del uso, los FPS, el TDP ni el tiempo de QEMU.
4. Cualquier cuota, clase de prioridad o afinidad queda sujeta a la
   autoridad concedida. No hay root, excepcion de juego ni identidad
   con permisos universales. Un plazo vencido conserva las obligaciones
   de cancelacion, invalidacion y retirada.

## Autoridad central y ejecucion distribuida

El BSP coordina altas, presupuestos y barreras de los ensayos actuales.
El objetivo es evitar que cada trabajo pequeno pase por C0 T0. Ring 0
en NASM conserva la autoridad sobre el tiempo de procesador, mapas,
interrupciones y handles. La politica de juego, servidor o escritorio
se decide en Rust en Ring 3. Se mantienen WAIT 0 e INVOKE 1.

| Decision propuesta | Responsable y prueba |
|---|---|
| Describir dependencias | El motor y el [HOST](../Ring3/HOST.md) identifican trabajos listos. Si B necesita el resultado de A, repartir B antes de tiempo rompe el contrato. Medir la cadena mas larga que impide terminar el cuadro. |
| Asignar por afinidad y plazo | El servicio Rust prefiere datos cercanos y trabajo urgente, con cuotas y tiempo reservado para entrada y audio. Medir migraciones y tiempo en cola. |
| Repartir carga desigual | Cada ejecutor consume su cola local. Un ejecutor libre puede tomar un lote independiente de otra cola del mismo dominio mediante robo de trabajo. Acotar intentos y comprobar generacion y propietario. No transferir handles ni punteros entre dominios. |
| Adaptar SMT | Comparar un hilo por nucleo con los hermanos activos. Si C0 T1 retrasa al MASTER o un hermano perjudica al hilo principal, reasignar ese trabajo o dormir el hermano. |
| Despertar por evento | Registrar la espera, volver a comprobar el estado y dormir solo si sigue pendiente. Un productor publica antes de notificar. Evento, cancelacion y plazo compiten por una unica resolucion de la generacion. |
| Explicar la decision | El monitor local de Ring 3 recibe datos filtrados por handle de lectura revocable. Registrar causa, CPU, cola, duracion y trabajo terminado. Medir el coste de observar y las muestras perdidas. |

Un hilo de juego saturado puede estar ejecutando una parte secuencial.
Mas ejecutores solo ayudan donde hay trabajo independiente. La distribucion
de ejemplo en [CPU y GPU](CPU-GPU.md) es una hipotesis. Para una escena
con mucha IA se puede dedicar C3 a IA y animaciones, pasar la preparacion
grafica a C4 y medir si quedan cubiertos audio y entrada. No fijar esa
tabla en el kernel.

## CPU, GPU y programas extranjeros

La CPU prepara simulacion, recursos y comandos de dibujo. Mientras simula
N+1, la GPU puede ejecutar N y una cola de copia preparar datos posteriores.
Cada dependencia tiene que resolverse antes del primer uso. Limitar cuadros
en vuelo y esperar la finalizacion de cada generacion antes de reciclar.
[VERRANO](../Ring3/VERRANO.md) podra evaluar comandos indirectos, seleccion de
objetos visibles y generacion de trabajo en la GPU AMD cuando haya hardware
y soporte del driver. Los kernels de computo se ejecutan en la GPU.
La autoridad sobre memoria y DMA permanece en el kernel de CPU.

Para un juego Windows x86-64 compatible, las instrucciones de CPU pueden
ejecutarse directamente cuando el perfil lo permita. [PROTON-X y CASA](../Ring3/PROTON-X-CASA.md)
deben resolver PE, bibliotecas, ABI, Win32, memoria virtual, excepciones,
hilos, sincronizacion, archivos, audio y dispositivos. Las llamadas
graficas requieren un camino de traduccion admitido. La compatibilidad
se comprueba por programa y el rendimiento por escena. Ninguna de las
dos propiedades se deduce de que el binario arranque.

## Como decidir si se aprovecha la CPU

| Objetivo FPS | Presupuesto de cuadro en ms | Fraccion que ocuparia esperar 1.25 ms |
|---:|---:|---:|
| 60 | 16.67 | 7.5 % |
| 120 | 8.33 | 15 % |
| 144 | 6.94 | 18 % |
| 240 | 4.17 | 30 % |
| 360 | 2.78 | 45 % |

El presupuesto se calcula como 1000 / FPS. La fraccion ilustra un turno
nominal completo del [ensayo local](SMP-LOCAL.md). No es el tiempo medido
de despertar ni una prediccion de FPS. A 240 FPS importa medir desde la
publicacion del evento hasta que el consumidor vuelve a ejecutar.

1. Repetir escena, resolucion, version, datos, refrigeracion y duracion.
   Separar cache fria, caliente y carga sostenida. Registrar la linea
   base y cambiar una sola variable por comparacion.
2. Comparar reparto libre, afinidad, un hilo por nucleo, SMT y robo de
   trabajo. Registrar tiempo util, espera activa, reposo, tareas por
   segundo, ocupacion por hilo y migraciones. Cada lote se cuenta una
   vez. La comprobacion del MASTER no vuelve a sumar el trabajo.
3. Para consola medir p50, p95 y p99 del tiempo de cuadro, cuadros
   tardios y latencia de entrada a presentacion. En servidor medir
   peticiones por segundo y p99. En escritorio medir respuesta al usuario
   y consumo en reposo. Con sensores validos incluir potencia media,
   temperatura, frecuencia efectiva y julios por unidad terminada.
4. Conservar un cambio si mejora el objetivo reproduciblemente sin
   perder plazos criticos, aislamiento ni estabilidad. Si sube el uso
   pero se mantienen los cuadros y empeora p99, descartar ese reparto.

## Evidencia y siguiente prueba

- Verde en QEMU para el reparto de [MASTER](MASTER-SMP.md), la
  preempcion local y el [intercambio entre dos servicios](../Ring3/SMP-RUST.md).
  El perfil intercambia 64 palabras por sentido en cada una de dos sesiones.
  Cada servicio usa 209 llamadas en la prueba normal, incluidas 16 denegaciones
  y el cierre. Los recuentos miden entradas al kernel.
- Amarillo para IPC sostenido, SMT adaptativo, robo de trabajo, telemetria
  fisica y rendimiento grafico. Medir p99 desde publicacion hasta retorno
  a CPL3 con mensajes repetidos. Contar despertares, CPU y plazos bajo
  la misma carga. Se prueba una reapertura entre dos parejas tras baja
  normal. Falta probar servicios de larga duracion con dispositivos.
- Rojo para trasladar el banco Q35 a metal, modificar limites electricos,
  conceder DMA sin aislamiento o prometer mas FPS sin mediciones.

## Control de SMT del coordinador

`python -B -m tools master_scaling_plan --bsp 0` lee la topologia del bloque
host de `Reports/amd-mp.json` y prepara un reparto. Usar el LAPIC del BSP
observado y evidencia actual de esa placa antes de tomar medidas. El comando
no modifica Ring 0, no ejecuta el ensayo y no demuestra rendimiento.

- 5: un hilo en cada nucleo de trabajo.
- 10: ambos hilos de esos cinco nucleos, con el hermano del MASTER libre.
- 11: agregar solo el hermano del MASTER.

Mantener iguales los 110 bloques de 256 enteros y verificar el total
`396478720`. La prueba de anfitrion coteja bloque y suma por LAPIC contra
las dos corridas normales del [banco QEMU 5/10/11](MASTER-SMP.md).
La variante de reposo [AMD_LOCAL](SMP-LOCAL.md) prueba aparte el despertar.
Esto verifica el reparto, no determina el mas rapido en el Ryzen. En el futuro
ejecutor, descartar el calentamiento y repetir todos los ordenes previstos.
Registrar bloques por segundo, latencia p95 de lote y espera del MASTER.
Separar tiempo de ejecucion de tiempo de arranque y conservar errores y
huella del ELF. Un hermano sin trabajo no debe quedar en espera activa durante
la medicion fisica. No usar tiempos de TCG como prueba de mejora en metal.
