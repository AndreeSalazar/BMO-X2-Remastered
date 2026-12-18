# Regla de admision de INVOKE

Una aplicacion declara lo que necesita. El sistema puede denegarlo,
conceder menos o pedir consentimiento. El handle identifica una concesion
que Ring 0 comprueba en cada uso. Conocer el numero no prueba autoridad.

## Pedir permiso y usarlo

1. El HOST lee requisitos. Declarar un recurso no concede derechos.
2. En el diseno de servicios, la aplicacion pide acceso por un canal
   que ya tenga concedido. El servicio de politica en Ring 3 comprueba
   el alcance y, si procede, consulta al usuario. La solicitud por si
   sola nunca crea una concesion. Sin canal se deniega.
3. Ring 0 solo admite una concesion inicial del perfil verificado o una
   delegacion autorizada. Para delegar, comprobar origen, destinatario,
   objeto y derecho de delegar. Los derechos concedidos deben ser un
   subconjunto de los efectivos del origen. No hay herencia automatica
   al crear procesos. La delegacion queda desactivada en el perfil actual.
4. Cada uso toma el contexto del estado supervisor. Resolver el token
   completo y comprobar vigencia, propietario, objeto, operacion, derecho
   y argumentos antes de modificar el recurso. Ni el tipo ni los permisos
   se aceptan de la aplicacion. Cero, token ajeno, vencido o sin derecho
   se rechazan sin revelar si otro contexto posee el objeto.
5. La retirada corta nuevos usos antes de reciclar el slot. Invalidar
   la generacion previa y retirar el slot si se agotaron las generaciones.
   Antes de admitir delegacion o reinicio general hay que demostrar que
   las concesiones derivadas y las esperas en curso quedan resueltas
   sin restaurar permisos de la instancia anterior.

El [BMO-X original](../../BMO/README.md) separa declaracion, concesion y
comprobacion. Su [modelo de autoridad](../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/task/autoridad.rs)
reserva excepciones para ejecutar y reiniciar. En Remastered, si se
incorporan, cada una exigira su propio objeto y derecho no delegable.
Ser escritorio, HOST, padre o primer proceso nunca basta.

## Operaciones admitidas hoy

En [amd_pair](Ring3/SMP-RUST.md) WAIT con plazo cero consulta un extremo.
Con un plazo de 1 a 25000000 ticks HPET puede bloquear hasta un aviso
o la revision del plazo. Los despertares no consumen llamadas de Rust.
INVOKE 1 publica una palabra e INVOKE 2 la recibe una vez. Consumir
retira el token y habilita el siguiente hasta completar 64 lecturas.
Una baja cancela el canal. INVOKE 3 exige el handle independiente de
finalizacion. Cada instancia comprueba que el numero de su par, cero,
un bit alto adicional, una segunda publicacion y el token retirado se
deniegan. El cliente tambien intenta enviar con el canal y terminar con
el permiso de cierre de la otra sesion. Ambos se deniegan incluso en
la fase correcta. La seleccion del LAPIC solo fija el contexto supervisor.

En [unified](Arquitectura/UNIFICADO.md#contrato-local) la fabrica se limita a la
sesion del lector. El trabajador solo puede responder a la peticion
activa con su permiso exacto. El token USB en ese contexto provoca baja.

En [servicios](Ring3/SERVICIOS.md#puerta), el gestor usa la fabrica y sus
canales. Cada trabajador solo puede responder con su propio permiso.
Los numeros de token se interpretan dentro de su perfil y contexto.

Estado `qemu`. El [banco ABI](../kernel/abi/CONTRACT.md) usa tres
concesiones fijas. El [despacho NASM](../kernel/abi/authorize.inc) comprueba la
combinacion exacta de token, slot y metadatos. Un bit adicional de
derechos o un reservado distinto de cero invalida la entrada. Solo se
acepta el contexto supervisor previsto para ese rol. El codigo no
interpreta RDI como direccion ni indice. La solicitud interactiva, los canales generales y
la delegacion dinamica siguen en diseno.

| Objeto y contexto | Operacion | Comprobacion adicional |
|---|---|---|
| Evento local de A | INVOKE, RSI=1 | SIGNAL y RDX=0 |
| Evento local de A | INVOKE, RSI=2 | El despacho actual exige SIGNAL y REVOKE, RDX=0 |
| Evento compartido de B | INVOKE, RSI=1 | SIGNAL, A esperando, RDX=0 |
| Evento receptor de A o slot local reciclado | Ningun INVOKE | Solo WAIT |
| Perfil USB independiente | Ningun INVOKE | Solo WAIT del dispositivo. Una llamada fuera del perfil termina la concesion |
| Entrada integrada, emisor | INVOKE sobre tx o control | [Envio y cancelacion](Dispositivos/ENTRADA-IPC.md#contrato-cerrado-de-la-sonda), derechos separados |
| Entrada integrada, reset | INVOKE(0x20007, 3, 0) | Solo driver en fase de reset de la segunda generacion, un uso |

En entrada integrada cada SEND aceptado consume un credito de los 64
de la tanda. Se valida el permiso antes de consultar ocupacion o saldo.
La presion devuelve -4 y la cuota agotada -7 con RDX a cero. Ningun
rechazo cobra credito. [WAIT de espacio](Dispositivos/ENTRADA-IPC.md#dos-esperas-y-cuotas)
puede vencer despues de aceptar una palabra. No repetir el envio.

El [permiso de reset](Dispositivos/ENTRADA-IPC.md#retirada-y-recuperacion) se
entrega en la pila limpia. Se coteja con la concesion supervisora. Solo
confirma el fin del reset del controlador ya asociado a esa instancia.
El cliente carece de selector PCI, puntero, direccion fisica o parametros
para ampliar el mapa. Un permiso incorrecto devuelve -2. WAIT o una
operacion o dato distinto devuelve -3 con el permiso correcto en reset.
Un exito destruye el contexto de reset y crea una entrada limpia del
servicio. El token deja de valer. El lector nunca recibe ese derecho.

Ejemplo del banco. A conoce el token emisor de B, `0x20002`. Si A lo
presenta a INVOKE, recibe `denied`. B puede usarlo para senalar durante
la espera de A. Tras reciclar el evento local de A, `0x10001` queda
invalido y `0x20001` permite solo esperar.

## Evidencia de rechazo

La [sonda Rust](../ring3/probes/authority.rs) ejecuta 32 llamadas con el
mismo codigo NASM. Incluye el valor cero, todos los bits a uno, generacion
ausente, futura y retirada, token USB, envio ajeno y bits altos en los
cuatro argumentos. El [informe](../Reports/ring0-entry.json) guarda
`authority.policy.rax_rdx` y la tabla final. Los casos `still_pending`,
`still_ready` y `new_pending` verifican el recurso antes y despues de
la unica revocacion valida. Cada rechazo devuelve RDX=0. La comprobacion
cubre resultados y estado observable. No garantiza tiempos constantes.

El verificador rechaza alteraciones de las instrucciones de seleccion,
dueno, operacion, derechos y generacion en el ELF enlazado. Una tabla
inicial con tokens duplicados o bytes reservados sucios tampoco se admite.
El banco de usuario solo recibe imagenes que superan el verificador.

El [perfil integrado de entrada](Dispositivos/ENTRADA-IPC.md) admite SEND mediante
INVOKE con RSI=1 y RDX como dato solo sobre tx del driver activo. El
lector solo puede esperar en rx. Para cancelar esa espera, el emisor necesita
ademas la concesion separada del indice 6 y la epoca de WAIT. Un envio
no lleva autoridad para cancelar. El numero del dispositivo enviado como
dato no concede derechos. El [canal general](Ring3/IPC.md) sigue en diseno.

## Criterio para ampliar la puerta

| Carril | Decision |
|---|---|
| Rojo | Bloquear comodines, acceso por identidad, reenvio arbitrario a hardware y operaciones que conceden permisos a quien las pide. |
| Amarillo | Mantener en diseno cualquier objeto nuevo sin justificacion de privilegio, limites, retirada o pruebas adversas. |
| Verde | Admitir solo la combinacion probada de perfil, objeto, operacion y derechos. |

Cada operacion nueva debe identificar consumidor, necesidad de CPL0,
argumentos y cotas, derecho exacto, efecto, coste y retirada. Registrar
la combinacion admitida, comprobar los bytes y probar exito, dueno
equivocado, derecho insuficiente, operacion desconocida, argumentos
invalidos y token retirado. Verificar que el rechazo no cambia el recurso.
Un selector desconocido nunca deriva a otro servicio.

Ejemplo futuro. Una aplicacion solicita reproducir audio. El servicio de
audio de Ring 3 interpreta el mensaje y valida la sesion del solicitante.
Ring 0 solo necesita mediar el canal autorizado. La aplicacion no recibe
el handle del dispositivo. La apertura del canal no autoriza al servicio
a ejercer todos sus permisos en nombre del cliente.

## Perfil aislado de plataforma

[Puerta NASM](../kernel/platform/gate.inc). Dos clientes fijos sobre un BSP.
A tiene los dos slots. B carece de concesiones y no hay delegacion. Se comprueban
continuacion, RSP, selector, token de 64 bits, propietario, objeto,
derecho y argumentos. El cliente no indica direcciones ni puertos.
Todas las operaciones exigen RDX=0 al entrar.

| Token | Llamada admitida | Efecto |
|---|---|---|
| 0x10004 | INVOKE, RSI=2 | Retirar la copia MADT y ejecutar INVLPG. Repetir devuelve -2. |
| 0x10005 | INVOKE, RSI=1 | Calibrar y armar la alarma corta. Ceder solo el derecho a cancelarla. |
| 0x10005 | INVOKE, RSI=2 | Cancelar si queda cuenta y no hay IRQ pendiente. Publicar solo WAIT. |
| 0x10005 | WAIT, RSI=0 | Recoger -5 una vez. El slot pasa a la segunda generacion. |
| 0x10005 | WAIT tras el cambio | Denegar con -2 sin consumir el permiso nuevo. |
| 0x20005 | WAIT, RSI=0 | Consumir el derecho antes de dormir. Entregar RAX=0 y RDX=1 una sola vez tras el plazo. |

La concesion inicial expone una copia fija en 0x404000. Un token ajeno
se deniega antes de tocar el reloj. Hay siete continuaciones de A y una de B.
Al entrar A para retirar la copia, el kernel suspende la operacion antes
de modificar el slot. B presenta ese mismo token vigente con RSI=2.
La puerta comun compara el propietario activo con el del slot y devuelve
-2. La lectura de B sobre 0x404000 provoca un fallo de pagina. Tras
[retirar B](Arquitectura/PLATAFORMA.md#dos-espacios-fijos), A completa la retirada.
Si B pudiera consumir el slot, el ensayo no llegaria al reloj. Una cancelacion tardia
se trata como fallo terminal de la sonda. No se acredita como retirada
exitosa ni se reactiva el slot. El cliente cancela su propia alarma antes
de WAIT. La cancelacion entre procesos se
ensaya en [entrada Q35](Dispositivos/ENTRADA-IPC.md#cancelacion-entre-procesos)
con otro contrato.
La cancelacion aceptada abre una [ventana de preempcion](Arquitectura/PLATAFORMA.md#planificador-minimo-con-preempcion)
antes del primer WAIT. B2 carece de handles y no tiene una continuacion
SYSCALL valida. Solo A puede cerrar la ventana al volver por 0x400072.
El despachador apaga los turnos antes de comprobar la operacion y el token.
La interrupcion de turno no publica derechos ni consume la cancelacion.
Con 0x20005, A puede [esperar mientras B2 sigue en CPU](Arquitectura/PLATAFORMA.md#fallo-de-b2-durante-wait-de-a).
B2 sigue sin concesiones. Su fallo no altera el resultado de A.

El [contrato de tiempo](Arquitectura/PLATAFORMA.md#temporizador-local) es exclusivo del
banco de plataforma y no amplia la lista de syscalls.
