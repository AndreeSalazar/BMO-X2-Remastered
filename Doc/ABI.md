# ABI inicial de Ring 3

Estado `diseno`. Los numeros de Remastered son propios. El HOST y los
clientes deben declarar el ABI de Remastered antes de cargar un binario.
El ABI 1 del BMO-X2 original usa INVOKE = 0 y WAIT = 1. La admision debe
rechazar esa ABI hasta que exista una adaptacion explicita y comprobada.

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

WAIT consulta el estado de un evento sin consumirlo en este primer perfil.
Al integrar el bloqueo, comprobar el evento antes y durante el registro de
la espera para evitar perder una senal. INVOKE verifica que la capacidad
pertenece al contexto llamante y autoriza la operacion solicitada.

El primer banco de CPL3 debe demostrar la operacion concedida, la denegada,
el rechazo de un selector distinto de 0 y 1, una consulta WAIT lista y
otra pendiente, y un fallo del cliente contenido. La prueba de plazo
y despertar pertenece al corte de tiempo. Las convenciones C, C++ y Rust
usan sus propios adaptadores al ABI de la puerta.
