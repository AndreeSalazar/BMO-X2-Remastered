# Entrada USB e IPC en el mismo arranque

Estado `qemu`. [Informe](../Reports/input.json), [contrato](../kernel/manifest.json)
bajo `input_pair` y [sitios y dependencias](../kernel/input/sites.json).
Solo Q35, un BSP, xHCI 00:05.0, AMD-Vi, IRQ10 y PIT. Una imagen de este
banco sustituye a las otras durante su prueba. El perfil de plataforma
ACPI/xAPIC sigue separado. El banco no toca un disco fisico.

## Separacion y coste

| Marcos desde la imagen | Propiedad y acceso |
|---|---|
| 0 | NASM supervisor RX. 3556 B en una pagina |
| 1 a 11 | Estado, tres pilas de kernel y siete tablas. 44 KiB |
| 12 y 15 | Driver Rust RX en 0x403000 y 0x404000. 5314 B |
| 13 | Pila del driver RW/NX, VA 0x402000 |
| 14 | Cola AMD-Vi, nunca pila del consumidor |
| 16 y 17 | DTE y PT de E/S. Junto a la cola suman 12 KiB |
| 18 | DMA RW/NX de la primera instancia. Cuarentena tras retirada |
| 19 y 20 | Consumidor Rust RX de 650 B en 0x400000 y pila privada RW/NX en 0x402000 |
| 21 | DMA RW/NX de reserva para una sola instancia nueva |

La reserva total es de 22 paginas o 88 KiB. Se cobran 56 KiB de datos
a Ring 0 y 28 KiB a Ring 3, incluidos los dos buffers DMA. El resto
es la pagina RX del kernel. La reserva aumenta 12 KiB de usuario frente
al banco USB de 19 paginas. No contar MMIO como RAM privada.

La [puerta](../kernel/input/gate.inc) usa dos zonas disjuntas de la pila
BSP. Cada una ocupa 128 B, con 40 B de IRETQ y 88 B de registros. La
segunda comienza 512 B por debajo del extremo. IST3 parte a 1024 B y
usa hasta 48 B. Los fallos de usuario disponen de RSP0 a 1536 B e IST1
para #PF. IST2 queda reservada para #DF. Solo se habilita el conjunto
x87/MMX/SSE2. Cada proceso tiene un area FX de 512 B.

El [relevo](../kernel/input/transfer.inc) ocurre en el BSP con IF y DF
a cero. Guarda las seis hojas de codigo, DMA y BAR del driver, las limpia,
cambia codigo y pila, recarga CR3 y restaura FX. La PT de usuario solo
tiene un escritor supervisor. El consumidor no ve el driver ni su memoria
de trabajo. No hay asignaciones por evento. Los formatos HID viven en
[Rust](../ring3/input/reader.rs).

## Contrato cerrado de la sonda

| Llamada | Entrada y resultado |
|---|---|
| INVOKE, RAX=1 | RDI=tx, RSI=1, RDX=palabra de 64 bits. Devuelve cero al aceptar o -4 si el buzon esta lleno |
| WAIT, RAX=0 | RDI=rx, RSI=0 consulta o 1 espera. RDX=0 al entrar. Devuelve la palabra solo en exito |
| WAIT, RAX=0 | RDI=tx, RSI=0 consulta espacio o 1 cede al lector si hay palabra pendiente. RDX=0 |
| WAIT, RAX=0 | RDI=dispositivo, RSI=RDX=0. Dormir con IRQ10 y rescate por PIT |

Para la generacion g los tokens valen `(g << 16) | indice`. El emisor
tiene los indices 3 y 4, el receptor solo el 5. Se compara el token
completo en el contexto activo. El cliente no proporciona direcciones de
retorno ni identificadores de proceso como autoridad. Una palabra de igual
valor que el token USB se entrega sin transferir derechos. Los errores
limpian RDX. -1 selector, -2 permiso o cierre, -3 argumentos, -4 ocupado
o vacio y -5 plazo del receptor. El registro de presencia es independiente
del valor. La prueba transporta cero y todos los bits a uno.

Con el receptor bloqueado, el productor ofrece una palabra y usa WAIT
de espacio. Al reanudar primero se comprueba retirada y despues si ya
vencio el tick de recepcion. Un timeout deja la palabra en el buzon
para el intento siguiente. El canal tiene una sola plaza y cada cliente
tiene un marco fijo. Esta version transfiere mediante buzon. No se ha
seleccionado una ruta directa por rendimiento.

El [reloj](../kernel/input/irq.inc) usa PIT periodico, divisor 65536.
Un tick es el siguiente avance del contador, sin promesa de duracion
minima. Se comprueba el plazo al recuperar el receptor. El emisor
no recibe una garantia de latencia de pared. Los topes de ejecucion en
CPL3 son dos ticks para el lector y 64 para el driver por tramo. Un bucle
que excede el tope cierra el perfil. No hay planificacion de procesos
arbitrarios. En reposo STI, HLT y CLI permiten revisar el anillo incluso
si IRQ10 permanece enmascarada. Este rescate tiene coste de despertares.
Los [vectores espurios del PIC](https://wiki.osdev.org/8259_PIC#Spurious_IRQs)
39 y 47 se verifican contra ISR. Para el segundo se reconoce la cascada
en el maestro. No se acreditan como entrada.

## Retirada y recuperacion

El [driver](../ring3/input/driver.rs) detiene xHCI antes de la trampa
controlada. El [kernel](../kernel/input/lifetime.inc) comprueba el origen,
el transporte detenido y la espera del consumidor. Enmascara IRQ,
desactiva bus master y decodificacion PCI, retira las hojas, invalida la
IOVA 0x1000 del dominio 1 y verifica el avance de la cola. Descarta
el buzon y retira ambos extremos. El viejo WAIT recibe -2. El consumidor
genera las liberaciones de teclado y mouse a partir de su propio estado.

Se permite una segunda generacion. Se limpia la pila completa del driver
y su estado FX, se sustituye el marco DMA y se vuelve a invalidar antes
de habilitar PCI. Se conserva el consumidor. En el segundo cierre se
entregan las liberaciones y se retiran las hojas finales sin reciclar
tokens. Un fallo no previsto no concede el reinicio de un dispositivo
potencialmente activo. Las condiciones no demostradas detienen el banco.

## Evidencia y limites

Ejecutar `python -B tools/input_bench.py` para repetir o agregar
`--record` para renovar el informe. El banco compila dos veces, lee
los segmentos, las 48 puertas, instrucciones, destinos, escrituras,
recursos y huellas. Se rechazan mutaciones antes de lanzar QEMU.
Los controles adversos se generan en el anfitrion. En `persistent` cada
muestra va desde la primera inyeccion QMP hasta observar en el diario
la liberacion de la tecla o del boton. Los percentiles usan el rango
entero superior. Se excluyen el arranque y la reconexion previa. El
recuento de palabras incluye estos mensajes de control y los de carga.
Las sondas `driver_spin` y `reader_spin` verifican el cierre al vencer
el presupuesto de CPU de cada cliente.

- Verde en QEMU para los casos aprobados del informe. El monitor compara
  el diario circular del consumidor con los eventos inyectados, los
  contadores de presion y entrega, los mapas y la traza de AMD-Vi.
- Amarillo para el rendimiento de IPC aislado, multiples productores,
  cancelacion arbitraria, recuperacion sin parada confirmada, topologias
  distintas, potencia y temperatura. Los tiempos de CPU corresponden
  al proceso QEMU en el anfitrion.
- Rojo para instalar este mapa en hardware fisico. Queda contrastar
  inventario, aislamiento y retirada en el equipo de destino.
