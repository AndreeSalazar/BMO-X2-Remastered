# Excepciones

Dueno del contrato de marcos y del estado de fallo. `early_faults.inc`
prueba #UD, #GP, #PF y #DF en CPL0. En #UD la CPU escribe 40 bytes en la pila
BSP. En #GP escribe 48 bytes en esa misma pila y el primer qword contiene
el codigo de error. Se usa el selector invalido `0x48` para provocar #GP.
#PF usa IST1, registra CR2 y comprueba el RSP BSP guardado.
Los manejadores usan RAX, RCX, RDX y RSI, conservan el marco, publican
RIP, error y direccion antes del vector, emiten `U`, `G`, `P` o `D` y
se detienen en HLT.
QEMU coteja el diario con los marcos y con el sitio de cada sonda.

#DF entra por IST2 con error cero. La variante de pila BSP agotada
provoca #PF al escribir el marco de #GP. Para el primer #PF del cliente
se transfiere el control a [la puerta CPL3](../abi/CONTRACT.md) antes
de emitir el marcador. El segundo #PF termina el banco.
La variante de fallo temprano inicia B en la lectura de supervisor. El
vector 14 conserva en un segundo diario RIP 0x400203, error 5 y CR2.
Se enmascara IRQ0, se retiran ambas concesiones del evento compartido y
se reanuda A con denied. El #PF final de A conserva el diario de B.

## Fallos del emisor por RSP0

El [selector NASM](sender.inc) recibe el vector en DL, RIP en RAX,
error o cero en RCX y cero en RSI. Exige CS 0x23, contexto B y fase 1.
RDI y flags son temporales. La ruta USB conserva su retirada independiente.
El primer #PF sigue en IST1 y #DF se detiene en IST2.

| Vector | Marco | RIP esperado de B | Error | Instruccion de prueba |
|---|---:|---|---|---|
| #DE 0 | 40 B | 0x400210 | Ninguno | DIV con ECX cero |
| #UD 6 | 40 B | 0x400210 | Ninguno | UD2 |
| #SS 12 | 48 B | 0x400214 | 0x30 | MOV SS con descriptor de datos no presente |
| #GP 13 | 48 B | 0x400210 | 0 | HLT desde CPL3 |
| #MF 16 | 40 B | 0x40021c | Ninguno | FWAIT tras operacion x87 invalida sin mascara |
| #AC 17 | 48 B | 0x400216 | 0 | Lectura desalineada con RFLAGS.AC y CR0.AM |
| #XM 19 | 40 B | 0x40021a | Ninguno | DIVSS de cero entre cero sin mascara de operacion invalida |

En una transicion desde CPL3, RSP0 de la TSS apunta a BSP superior
menos 1536. El mayor marco ocupa los bytes entre -1584 y -1536 sin
incluir el extremo superior. Los marcos de retorno de A y B terminan en
0 y -512. IST3 acaba en -1024. Los cuatro intervalos quedan separados
dentro de una pagina. El selector no usa push ni cambia RSP. El vector
se registra en el byte 30 del diario antes de retirar el envio y la
recepcion. El valor inicial 0xff permite distinguir #DE del caso sin
fallo registrado. La direccion de B queda a cero en los siete casos.

El [banco](../../tools/core/fault_contract.py) sustituye solo el prefijo
de B en la pagina RX del cliente antes de arrancar. Para #SS cambia
ademas el descriptor 0x30 a datos de usuario sin presencia y usa
el selector 0x33. El verificador exige el parche exacto y comprueba
la huella del cliente original al restituirlo en una copia local.
El unico cambio permitido en la pila B es el valor 0x40202 usado por
la sonda de alineacion para activar AC antes de la lectura.

QEMU coteja vector, RIP, CS, IF, AC, RSP 0x402ff8, SS, error, diario y
controles CR0 y CR4. A recibe denied, completa cinco llamadas adicionales
y conserva XMM0. El #PF final de A termina el banco. Quedan pendientes
los fallos fuera de la espera y la recuperacion de procesos generales.

## Evidencia por acelerador

En QEMU TCG los casos de #AC y #XM alcanzaron el UD2 de control en
0x40021a y 0x40021e respectivamente. Se exige ese RIP exacto y se
registra observed=false. El resto de discrepancias bloquea el banco.
El camino de control demuestra la contencion de #UD, no la del vector
solicitado. En QEMU WHPX el banco exige los siete vectores y las mismas
respuestas del receptor que en TCG para cada ELF. El monitor WHPX puede
informar HLT=0. En ese perfil se exige KP y el RIP inmediatamente
despues del HLT verificado (entrada + 864). Se registra el valor observado
sin atribuirle una parada fisica. Ver [informe](../../Reports/ring0-entry.json).
