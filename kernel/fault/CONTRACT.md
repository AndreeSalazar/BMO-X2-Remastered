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
