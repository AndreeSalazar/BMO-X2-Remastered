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

## #UD y #GP del emisor

El [selector NASM](sender.inc) recibe el vector en DL, RIP en RAX,
error en RCX y cero en RSI. Exige el marco de 40 bytes de #UD o el de
48 de #GP, CS 0x23, contexto B y fase 1. IF y DF estan a cero. RDI y
flags son temporales. Los demas casos conservan la parada de diagnostico.
La ruta USB mantiene su retirada independiente. El primer #PF sigue en
IST1 y #DF se detiene en IST2.

En una transicion desde CPL3, RSP0 de la TSS apunta a BSP superior
menos 1536. El mayor marco ocupa los bytes entre -1584 y -1536 sin
incluir el extremo superior. Los marcos de retorno de A y B terminan en
0 y -512. IST3 acaba en -1024. Los cuatro intervalos quedan separados
dentro de una pagina. El selector no usa push ni cambia RSP. El vector
se registra en el byte 30 del diario antes de retirar el envio y la
recepcion. El campo de direccion de B vale cero para #UD y #GP.

En las variantes sender_ud y sender_gp, el banco coloca UD2 o HLT y
NOP al comienzo de B. El verificador coteja esos dos bytes y comprueba
la huella del cliente original al restituirlos en una copia local.
QEMU coteja el vector, RIP 0x400210, CS, IF, RSP 0x402ff8, SS y el
error cero de #GP. La pila B queda limpia. A recibe denied, completa
cinco llamadas adicionales y conserva XMM0. El #PF final de A termina
el banco. Quedan pendientes otros vectores, fallos fuera de la espera
y la recuperacion de procesos generales.
