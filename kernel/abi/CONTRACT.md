# Frontera CPL3

Perfil `qemu` de [ABI](../../Doc/ABI.md). Solo se acepta el
[cliente fijo](../../ring3/probes/first.rs), enlazado como carga R/NX
y mapeado RX en usuario. La pila limpia inicial termina en 0x403000.
IRETQ recibe CS 0x23, SS 0x1b, RIP 0x400000, RSP 0x402ff8 y RFLAGS 2 en A. B recibe 0x202 durante la espera.
Los registros generales restantes entran a cero. Ambos marcos IRETQ
ocupan 40 bytes en BSP. La puerta cambia a la pila supervisora antes de
escribir. Admite solo el RSP 0x402ff0 y dieciseis continuaciones cotejadas con
el codigo Rust. Un retorno ajeno detiene la sonda con X.

El primer objeto es un evento local. El handle 0x10001 identifica slot 1 y
generacion 1, solo en la primera instancia. En este objeto WAIT solo admite plazo cero.
INVOKE 1 activa el evento e INVOKE 2 revoca el handle. RDX debe ser cero.
El slot local se retira con derechos cero, borra su evento, suma 0x10000
al token y publica solo WAIT. Si la suma desborda, queda retirado.
No hay delegacion, comodin ni autoridad por identidad.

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
| WAIT receptor, 4096 ticks | -4 | -2 |
| WAIT receptor fuera de limite | -3 | -2 |
| WAIT receptor, mil millones de ticks | 0 | -2 |
| INVOKE emisor | -2 | 0 |
| WAIT emisor tras retirada | -2 | -2 |
| WAIT 0x20001 | -4 | -2 |
| INVOKE 0x20001 | -2 | -2 |
| WAIT 0x10001 anterior | -2 | -2 |

La tabla supervisora de [concesiones](grants.inc) ocupa 48 bytes. La
busqueda compara el token completo y recorre hasta tres entradas de 16
bytes. Comprueba dueno, objeto y derechos antes de operar. El segundo
objeto tiene un receptor 0x10002 en A y un emisor 0x20002 en B.
El primer fallo de A retira los derechos antes de devolver el control a B.
Los registros temporales RCX y R11 se limpian al salir de la puerta.

RDX vale 1 solo al observar el evento listo. Cada respuesta ocupa 16
bytes de la pila privada desde 0x402100. El cliente deja CS y una marca
en 0x402fe8 e intenta leer la entrada del kernel. El primer #PF CPL3
retira la autoridad, cambia la pila y reanuda el emisor. El segundo termina la prueba en IST1. QMP comprueba ambas pilas
por direccion fisica y el marco final con error 5.

La tabla corresponde al caso con senal. Si B deja de cooperar,
la [IRQ](../time/CONTRACT.md) devuelve -4 a A. Si B provoca #PF antes de
senalar, la retirada devuelve -2. En ambos casos A completa sus 16 llamadas.
Los marcos FX se miden en [CPU](../cpu/CONTRACT.md). La asignacion dinamica
de objetos y la contencion de fallos arbitrarios quedan pendientes.
