# Entrada USB e IPC en el mismo arranque

Estado `qemu`. [Informe](../Reports/input.json), [contrato](../kernel/manifest.json)
bajo `input_pair` y [sitios y dependencias](../kernel/input/sites.json).
En Q35 un BSP ejecuta el [inventario ACPI y PCI](INVENTARIO-ACPI.md)
antes de cambiar CR3. El mismo ELF descubre xAPIC, HPET, AMD-Vi y
xHCI, verifica la linea INTx y ejecuta el planificador con USB e IPC.
La sonda de [plataforma](PLATAFORMA.md) se conserva como regresion.
El ensayo usa discos virtuales.

## Separacion y coste

| Marcos desde la imagen | Propiedad y acceso |
|---|---|
| 0 | NASM supervisor RX. 3755 B de entrada, proteccion y cambios de contexto |
| 1 a 11 | Estado, tres pilas de kernel y siete tablas. 44 KiB |
| 12 y 14 | Driver Rust RX en 0x403000 y 0x404000. 5894 B |
| 13 | Pila del driver RW/NX, VA 0x402000 |
| 15 | Cola AMD-Vi RW/NX. El inventario escribe el RID en la primera orden |
| 16 y 17 | DTE y PT de E/S. Junto a la cola suman 12 KiB |
| 18 | DMA RW/NX de la primera instancia. Cuarentena tras retirada |
| 19 y 20 | Consumidor Rust RX de 912 B en 0x400000 y pila privada RW/NX en 0x402000 |
| 21 | DMA RW/NX de reserva para una sola instancia nueva |
| 22 | NASM supervisor RX. 3171 B de inventario, calibracion, reloj e IRQ |

La reserva total es de 23 paginas o 92 KiB. Se cobran 56 KiB de datos
a Ring 0 y 28 KiB a Ring 3, incluidos los dos buffers DMA. Las dos paginas RX del
kernel suman 6926 B de codigo. Frente a 6055cf6 el inventario y sus
controles cuestan 1662 B netos y cero paginas. El estado ocupa 3968 B, con
864 B de limites y mapas de retorno de los clientes. Quedan 128 B.
Las ventanas MMIO de supervisor y usuario no son RAM privada.

La [puerta](../kernel/input/gate.inc) usa dos zonas disjuntas de la pila
BSP. SYSCALL usa 128 B y la preempcion 160 B en la misma zona. La
segunda comienza 512 B por debajo del extremo. IST3 parte a 1024 B y
usa hasta 160 B. Los fallos de usuario disponen de RSP0 a 1536 B e IST1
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
| WAIT, RAX=0 | RDI=tx, RSI=0 consulta espacio o 1 cede al lector si hay palabra o relevo pendiente. RDX=0 |
| WAIT, RAX=0 | RDI=dispositivo, RSI=RDX=0. Dormir con la IRQ de xHCI, xAPIC y respaldo HPET |
| WAIT, RAX=0 | RDI=control, RSI=2, RDX=0. Devuelve la epoca activa en RDX o -4 si no existe |
| INVOKE, RAX=1 | RDI=control, RSI=2, RDX=epoca. Solo cancela el WAIT del lector de su propio canal |

Para la generacion g los tokens valen `(g << 16) | indice`. El emisor
tiene los indices 3, 4 y 6 (dispositivo, tx y control), el receptor solo el 5. Se compara el token
completo en el contexto activo. El cliente no proporciona direcciones de
retorno ni identificadores de proceso como autoridad. Una palabra de igual
valor que el token USB se entrega sin transferir derechos. Los errores
limpian RDX. -1 selector, -2 permiso o cierre, -3 argumentos, -4 ocupado
o vacio, -5 plazo del receptor y -6 espera cancelada por el otro proceso. El registro de presencia es independiente
del valor. La prueba transporta cero y todos los bits a uno.

## Cancelacion entre procesos

El lector arma una espera de 50 ms en el contador HPET de 100 MHz. Cada
registro incrementa una epoca de 64 bits y agotar el contador detiene el
perfil. El emisor necesita el permiso de control vigente, independiente
de tx. La epoca se conserva al cambiar de generacion. Bajo IF=0 en un
solo BSP, el kernel resuelve la solicitud en este orden.

| Condicion | Resultado |
|---|---|
| Extremo ajeno, instancia retirada, espera ausente o epoca obsoleta | -2 sin tocar al lector. Una epoca cero es argumento invalido (-3) |
| Palabra en buzon | -4. El mensaje se conserva para la via de recepcion |
| Tiempo igual o posterior al plazo | Ambos reciben -5. El plazo se cuenta una vez |
| Antes del plazo | Se compromete la cancelacion. El lector recibe -6 y el emisor recibe 0 cuando el lector vuelve a esperar |

El retiro del canal devuelve -2 al lector por una via separada. Un
mensaje tardio permanece en el buzon para el siguiente intento. El
nuevo WAIT lleva otra epoca. Las alarmas del sistema siguen activas al
cancelar una espera individual. La prueba contrasta en reposo que las
epocas creadas coincidan con las entregas a lectores dormidos, los
vencimientos, las cancelaciones externas, los cierres y la espera activa.

## Preempcion y reposo

El [reloj](../kernel/input/clock.inc) normaliza CS y SS, comprueba
IA32_APIC_BASE y PAT, y toma la mediana de tres muestras HPET de al menos
12,5 ms. Programa el xAPIC periodico con divisor 16 para un turno nominal
de 6,25 ms. El vector 49 marca turnos. El comparador 2 del HPET entrega
MSI al vector 48 cada 25 ms y rescata el turno si han pasado al menos
12,5 ms desde el ultimo. Ambos dependen de poder entregar una IRQ al BSP.
Falta cobertura si se pierden los dos. El PIT permanece enmascarado.
El PIC entrega la linea validada por ExtINT solo en WAIT. El vector 63 es espurio
del APIC. En CPL0 solo se habilita IF en los dos STI, HLT, CLI verificados.

El [planificador](../kernel/input/schedule.inc) cede al lector si tiene
un marco suspendido, una palabra para su espera o un plazo vencido. El
lector puede ceder por IRQ al driver interrumpido. Nunca se despacha un
proceso que sigue bloqueado. El temporizador comprueba RIP contra los
inicios de instruccion reconstruidos con Capstone. IST3 guarda quince
registros y cinco campos de IRETQ. Los copia a la zona del dueno antes
de reutilizar IST3. Se alternan PT, CR3 y FX. Los presupuestos de
512 interrupciones de turno para el driver y 16 para el lector se
renuevan al dormir en el dispositivo o registrar WAIT del lector,
respectivamente. Son cotas de turnos observados, no de tiempo de pared.
Un bucle que las agota termina la prueba.

Los [vectores espurios del PIC](https://wiki.osdev.org/8259_PIC#Spurious_IRQs)
39 y 47 se verifican contra ISR. Para el segundo se reconoce la cascada
en el maestro. No se acreditan como entrada.

## Retirada y recuperacion

El [driver](../ring3/input/driver.rs) detiene xHCI antes de la trampa
controlada. El [kernel](../kernel/input/lifetime.inc) comprueba el origen,
el transporte detenido y la espera del consumidor. Enmascara IRQ,
desactiva bus master y decodificacion PCI, retira las hojas, invalida la
IOVA 0x1000 del dominio 1 y verifica el avance de la cola. Descarta
el buzon y retira ambos extremos y el permiso de control. El viejo WAIT recibe -2. El consumidor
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
los segmentos, las 64 puertas, instrucciones, destinos, escrituras,
recursos y huellas. Se rechazan mutaciones antes de lanzar QEMU.
Los controles adversos se generan en el anfitrion. En `persistent` cada
muestra va desde la primera inyeccion QMP hasta observar en el diario
la liberacion de la tecla o del boton. Los percentiles usan el rango
entero superior. Se excluyen el arranque y la reconexion previa. El
recuento de palabras incluye estos mensajes de control y los de carga.
Las sondas `driver_spin` y `reader_spin` verifican el cierre al vencer
el presupuesto de CPU de cada cliente.

- `preempt` y `lost_slice` introducen trabajo Rust acotado y comparan
  R10 con XMM0. Exigir relevo en ambos sentidos y entrada posterior.
  En el segundo caso el vector 49 se enmascara tras calibrar.
- `cancel_equal` y `cancel_after` sustituyen solo la lectura HPET de
  CANCEL por el plazo exacto o el maximo de 64 bits. Son controles
  deterministas del comparador. El caso normal usa el reloj sin alterar.
- `no_msi` retira la capacidad de respaldo antes del arranque.
  `bad_resume` omite el bit de la instruccion interrumpida y exige cierre
  con cero hojas de usuario, cero traducciones DMA y cero permisos.

- Verde en QEMU para los casos aprobados del informe. El monitor compara
  el diario circular del consumidor con los eventos inyectados, los
  contadores de presion y entrega, los mapas y la traza de AMD-Vi.
- Amarillo para el rendimiento de IPC aislado, multiples productores,
  cancelacion arbitraria, recuperacion sin parada confirmada, topologias
  distintas, potencia y temperatura. Los tiempos de CPU corresponden
  al proceso QEMU en el anfitrion.
- Rojo para instalar este mapa en hardware fisico. Queda contrastar
  inventario, aislamiento y retirada en el equipo de destino.
