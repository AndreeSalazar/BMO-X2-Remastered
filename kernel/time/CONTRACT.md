# Tiempo e interrupcion del emisor

Estado `qemu`. El perfil Q35 usa un BSP. El TSC mide ticks relativos
y el PIT provoca la revision del plazo. Se comprueba CPUID y se acota
cada lectura con LFENCE. El contador se compara por diferencia de 64
bits. Un tick TSC no representa una unidad fija de tiempo civil.

| Plazo del receptor | Accion |
|---|---|
| 0 | Consulta inmediata |
| 1 a 4096 | Sondeo hasta 65536 lecturas. Parada X si no progresa |
| 4097 a 1000000000 | Guardar A y ejecutar B con IRQ0 habilitada |
| Mayor | invalid_argument antes de suspender |

## Propiedad y orden

A registra el inicio antes de transferir la CPU. Los marcos de A y B
ocupan 40 bytes de IRETQ y 88 de registros enteros. Sus extremos superiores
estan a 0 y 512 bytes del final de la pagina BSP. RAX y RDX devuelven
el resultado. RCX y R11 se limpian. La PT cambia la pila visible y se
recarga CR3 antes de reanudar. El perfil FX se describe en
[CPU](../cpu/CONTRACT.md).

Con IF=0, el banco remapea los PIC a 32 y 40, configura el canal 0 del
PIT en modo 2 con divisor 11932 y deja solo IRQ0 sin mascara. La puerta
32 es DPL0 e IST3. El marco de 40 bytes y dos registros de 8 bytes
se alojan 1024 bytes debajo del extremo superior del BSP, sin solapar
los contextos. IST3 comparte la pagina BSP, sin guarda adicional propia.
El emisor entra con IF=1. SYSCALL limpia IF por FMASK. El manejador
confirma el origen de usuario y la fase, registra RIP y contador, emite
EOI y consulta TSC. Si queda plazo, restaura el marco interrumpido.
En caso contrario enmascara IRQ0 y retira el permiso de envio antes de
reanudar A. El sondeo de plazo largo tiene la granularidad del PIT.

Referencias del perfil emulado. [PIC](https://wiki.osdev.org/8259_PIC)
y [PIT](https://wiki.osdev.org/Programmable_Interval_Timer).

## Casos de cierre

- Fases 0 y 1. Inicio y receptor suspendido.
- Fases 2 y 3. B senala y se suspende. El intervalo decide entre exito
  y timeout. El #PF posterior de A permite que B termine sus llamadas.
- Fase 4. B procesa informes HID sinteticos y permanece en PAUSE/JMP.
  QMP coteja RIP 0x4004a2 o 0x4004a4, CS 0x23, IF, SS, RSP, IST3,
  contador no nulo e intervalo de al menos mil millones de ticks.
  Se descarta B para esta prueba. A devuelve timeout.
- Fase 5. B sufre una [excepcion contenida](../fault/CONTRACT.md) antes de senalar. Se cancela la espera con denied.
  El banco contrasta el diario separado y la pila de A.

El temporizador limita la espera de A en este perfil. El banco carece de
planificacion periodica general, recuperacion de IRQ ajenas, SMP y
evidencia del enrutamiento fisico de interrupciones en Ryzen.

## Perfil excluyente de interrupcion de dispositivo

`device_irq.inc` usa el PIC en Q35. La linea PCI debe indicar INTA e IRQ10.
ELCR configura nivel. Se habilita la cascada y el esclavo solo al esperar.
WAIT entra con IF=0 y sin pila prestada, construye 40 bytes en la BSP y
duerme con STI y HLT contiguos. La puerta 42 usa IST3, exige CS=8 y RIP
en el CLI de retorno, enmascara el esclavo, envia EOI a ambos PIC y cuenta
el despertar. Solo RAX cambia en la IRQ. El marco de WAIT devuelve RAX,
RCX y R11 a cero mediante IRETQ. Rust confirma IMAN y drena el anillo.
La espera sin plazo se mantiene incluso sin perifericos. Requiere una
linea funcional. No hay temporizador de rescate si el controlador calla.
