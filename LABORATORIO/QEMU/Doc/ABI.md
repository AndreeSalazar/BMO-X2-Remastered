# ABI inicial de Ring 3

Estado `qemu` para el [perfil fijo](../kernel/abi/CONTRACT.md).
La admision general de paquetes permanece en diseno. Los numeros de Remastered son propios. El HOST y los
clientes deben declarar el ABI de Remastered antes de cargar un binario.
El ABI 1 del BMO-X2 original usa INVOKE = 0 y WAIT = 1. La admision debe
rechazar esa ABI hasta que exista una adaptacion explicita y comprobada.

El ensayo [amd_pair](Ring3/SMP-RUST.md) mantiene los dos selectores en
dos CPU distintas. Ambos extremos usan una unica continuacion SYSCALL.
Los tokens del ensayo son locales y caducan dentro de la misma sesion.
En ese perfil RSI en WAIT admite de 0 a 25000000 ticks del HPET Q35
de 100 MHz. Cero consulta y un valor positivo permite dormir. RDX debe
ser cero. El vencimiento sin evento devuelve -4 y conserva el extremo.
El exito habilita una lectura. La cancelacion retira el extremo con -2.
En amd_pair el token de la generacion g es el inicial mas 256 por g.
Solo se admite el token activo del contexto. Tras 64 lecturas caduca
el canal y queda el permiso independiente de cierre. La formula solo
pertenece al banco. Conocerla no concede permisos. En la segunda pareja
el BSP suma 40000h a las bases de canal y cierre. Solo la primera pareja
puede dar paso a una segunda y debe terminar sin fallos.

El [perfil de servicios](Ring3/SERVICIOS.md#puerta) agrega objetos locales
a las mismas dos llamadas. Solo permite instanciar la plantilla medida.

### Variante residente en QEMU

[Contrato de recuperacion](Ring3/RESIDENTE.md). WAIT=0 e INVOKE=1 se
conservan. En este banco la operacion 4 de INVOKE sobre un canal vigente
permite cancelar la instancia local solo en fase de envio y con dato cero.
No es un selector de syscall adicional ni una orden general de proceso.
La [05](Metal/SONDA-05.md) prueba este contrato con el reloj de placa
y rechaza reiniciar tras #PF. No trasladar esta operacion ni sus cuotas
a la 04B o al ABI congelado.

## Carga y autoridad

El HOST en Rust interpreta encabezados de paquetes, formatos de productor
y metadatos. El cargador de Ring 3 decide si el paquete y su perfil son
compatibles. Los encabezados del paquete evolucionan en esa frontera. El
kernel recibe operaciones acotadas sobre objetos propios y toma la
decision final de mapear, iniciar o conceder recursos.

Para el primer cliente CPL3 el contrato de arranque propuesto tiene
cuatro valores de 64 bits en orden fijo. Estado de diseno.

| Campo | Interpretacion en Ring 0 |
|---|---|
| Version | Selecciona el layout exacto. Una version desconocida falla antes de crear el contexto. |
| Espacio de direcciones | Identificador de un objeto de memoria administrado por Ring 0. |
| RIP inicial | Direccion canonica de usuario dentro de una region de codigo RX de ese espacio. |
| RSP inicial | Direccion canonica y alineada que satisface el contrato de pila RW/NX de usuario. |

El primer cliente de prueba proviene de una imagen identificada por el
banco de arranque. Los permisos de memoria se verifican sobre los
mapeos que aplica Ring 0. Una declaracion del HOST expresa requisitos.
Las capacidades efectivas pertenecen al proceso y las concede Ring 0.
El layout anterior y la puerta de llamadas tienen versiones propias
respecto del formato de paquetes.

## Autoridad por handles

La [regla de admision de INVOKE](INVOKE.md) distingue solicitar permiso,
recibir una concesion y usarla. Enumera las operaciones del perfil fijo
y las condiciones para ampliar la puerta.

El ABI carece de root, identidad con privilegio global y handle comodin.
El cero es invalido. Un numero de handle se resuelve en la tabla del
contexto llamante. El kernel verifica el objeto, su tipo, su generacion,
la operacion y los derechos efectivos. Un identificador de otro proceso
solo puede referirse a un permiso que el llamante tenga en su propia tabla.

El arranque siembra para cada servicio un inventario explicito de
capacidades minimas. La delegacion requiere un derecho de delegar y
solo puede reducir los derechos disponibles. La retirada invalida la
generacion anterior antes de reutilizar la entrada. Si una generacion
ya no puede avanzar sin reutilizar un valor, la entrada se retira.
Las politicas de servicio y las identidades administrativas de Ring 3
se expresan con concesiones acotadas al objeto.

Estos son requisitos de diseno del primer banco CPL3. Debe demostrar
una concesion valida, el rechazo de cero, de un tipo u operacion ajenos
y de un handle retirado, y demostrar que reiniciar un servicio no
restaura los derechos de su instancia anterior.

## Una instruccion, dos servicios

El cliente entra desde CPL3 por `SYSCALL`. El selector es el RAX completo.
La operacion se elige por igualdad con 0 o 1. Cualquier otro valor devuelve
`unknown_call` sin ejecutar un servicio. Este primer contrato pasa enteros
de 64 bits y mantiene los buffers de usuario fuera de la interfaz.

| Registro | WAIT (0) | INVOKE (1) |
|---|---|---|
| RAX, entrada | 0 | 1 |
| RDI | Identificador de capacidad de evento | Identificador de capacidad del objeto |
| RSI | Plazo relativo en ticks. 0 consulta de inmediato | Operacion sobre el objeto |
| RDX, entrada | Reservado, debe ser 0 | Argumento escalar |
| RAX, salida | Estado | Estado |
| RDX, salida | 1 si el evento esta listo. 0 en error | Valor escalar si tiene exito. 0 en error |

RCX y R11 quedan alterados por la instruccion. El cliente espera conservar
los demas registros de proposito general, salvo RAX y RDX, y su pila de
usuario. La puerta usa una pila supervisora y valida el estado de retorno
antes de volver a CPL3. Un retorno invalido termina el contexto.

| RAX con signo | Nombre | Significado |
|---:|---|---|
| 0 | `ok` | Operacion completada o evento listo |
| -1 | `unknown_call` | Selector fuera de las dos puertas |
| -2 | `denied` | Capacidad ausente, revocada o sin derecho |
| -3 | `invalid_argument` | Operacion o argumento fuera del contrato |
| -4 | `timeout` | Evento pendiente al consultar o al vencer el plazo |

WAIT consulta el evento local con plazo cero. En el evento compartido,
el receptor puede esperar hasta mil millones de ticks TSC. El emisor
solo tiene derecho a senalar. El perfil de [tiempo](../kernel/time/CONTRACT.md)
define el sondeo corto, el cambio de contexto y la interrupcion del emisor. Si este falla, WAIT devuelve denied.
Al integrar el bloqueo, comprobar el evento antes y durante el registro de
la espera para evitar perder una senal. INVOKE verifica que la capacidad
pertenece al contexto llamante y autoriza la operacion solicitada.

Una llamada denegada devuelve un error al llamante. Un fallo de CPL3
debe terminar o suspender solo el contexto culpable, actualizar sus
recursos y conservar el progreso de otros contextos. Una excepcion
fatal del propio nucleo puede registrar su estado y ejecutar `HLT`.
El banco de arranque actual prueba esa tercera ruta desde CPL0.

El [despacho del perfil fijo](../kernel/abi/authorize.inc) resuelve un
token local o el unico extremo compartido posible segun el selector.
Una concesion del perfil USB no tiene validez aqui. El banco de autoridad
ejercita 32 solicitudes, incluidas las de argumentos altos y la revocacion
invalida de un evento que ya esta listo.

El banco CPL3 demuestra la operacion concedida, la denegada,
el rechazo de un selector distinto de 0 y 1, una consulta WAIT lista y
otra pendiente, vencimiento, despertar y reanudacion de A tras [fallos del emisor B](../kernel/fault/CONTRACT.md).
El perfil local revoca 0x10001 y vuelve a conceder el slot como 0x20001
solo para WAIT. Se deniega tanto el uso del token anterior como INVOKE
sobre la nueva concesion. Las convenciones C, C++ y Rust
usan sus propios adaptadores al ABI de la puerta.

## Canales propuestos

El [diseno de IPC](Ring3/IPC.md) propone dos extremos, una palabra por envio
y un WAIT que consume un dato solo en el extremo receptor. Requiere
versionar el contrato de objeto, fijar la operacion y el error de
saturacion y verificar la imagen antes de admitirlo. Los eventos
actuales conservan sus resultados y no transportan palabras de usuario.

## WAIT del perfil USB

Un solo servicio, handle 0x10003, RAX=0 y RDI=handle. El stub Rust ocupa
0x403000, retorna de SYSCALL a 0x403004 y usa la pila del marco 13. No
consume argumentos opcionales. La espera sin plazo devuelve RAX=0 al
despertar. El driver valida los eventos pendientes, incluso si la linea
esta compartida. El perfil cerrado no concede INVOKE ni otros objetos.
Una llamada fuera del contrato termina la concesion por la misma ruta de
retirada del dominio. El banco ABI anterior permanece independiente.
