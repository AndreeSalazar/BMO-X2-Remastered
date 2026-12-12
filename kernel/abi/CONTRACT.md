# Frontera CPL3

Perfil `qemu` de [ABI](../../Doc/ABI.md). Solo se acepta el
[cliente fijo](../../ring3/probes/first.rs), enlazado como carga R/NX
y mapeado RX en usuario. La pila limpia inicial termina en 0x403000.
IRETQ recibe CS 0x23, SS 0x1b, RIP 0x400000, RSP 0x402ff8 y RFLAGS 2.
Los registros generales restantes entran a cero. Ambos marcos IRETQ
ocupan 40 bytes en BSP. La puerta cambia a la pila supervisora antes de
escribir. Admite solo el RSP 0x402ff0 y ocho continuaciones cotejadas con
el codigo Rust. Un retorno ajeno detiene la sonda con X.

El unico objeto es un evento. El handle 0x10001 identifica slot 1 y
generacion 1, solo en la primera instancia. WAIT sondea con plazo cero.
INVOKE 1 activa el evento e INVOKE 2 revoca el handle. RDX debe ser cero.
No hay reuso, delegacion, comodin ni autoridad por identidad.

| Orden de llamadas | Primera instancia RAX | Segunda instancia RAX |
|---|---:|---:|
| WAIT pendiente | -4 | -2 |
| INVOKE con handle cero | -2 | -2 |
| Selector 0x100000001 | -1 | -1 |
| Operacion 3 | -3 | -2 |
| Activar | 0 | -2 |
| WAIT listo | 0 | -2 |
| Revocar | 0 | -2 |
| WAIT retirado | -2 | -2 |

RDX vale 1 solo al observar el evento listo. Cada respuesta ocupa 16
bytes de la pila privada desde 0x402100. El cliente deja CS y una marca
en 0x402fe8 e intenta leer la entrada del kernel. El primer #PF CPL3
retira la autoridad, cambia la pila y arranca otra instancia del mismo
codigo. El segundo termina la prueba en IST1. QMP comprueba ambas pilas
por direccion fisica y el marco final con error 5.

Es un relevo secuencial. Quedan pendientes los plazos, una tabla general
de objetos, la reanudacion de tareas independientes, el aislamiento de
estado extendido y la recuperacion general de fallos.
