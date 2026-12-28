# IPC entre dos servicios de Ring 3

En [amd_pair](SMP-RUST.md) dos servicios Rust en procesadores distintos
usan WAIT bloqueante con plazo y una IPI. Cada extremo recibe una palabra
por generacion durante 64 intercambios. Un plazo vencido sin evento
conserva el token. Consumir lo retira. Dos celdas por emisor permiten
reutilizacion dentro de la sesion bajo el [contrato del canal](SMP-RUST.md#contrato-del-canal).
La cancelacion es terminal. Tras una primera sesion correcta, el BSP
puede crear una segunda pareja con cuatro hojas reinstaladas tras la
[barrera de retirada](SMP-RUST.md#memoria-y-retirada). Los tokens de
ambas parejas pertenecen a rangos disjuntos.
El [MASTER](../CPU/MASTER-RENDIMIENTO.md#evidencia-y-siguiente-prueba)
conserva dos selectores.

En [unified](../Arquitectura/UNIFICADO.md) el buzon USB sigue usando WAIT e INVOKE.
El lector combina el envio y la espera de respuesta en un INVOKE de
servicio con plazo de 50 ms. El trabajador responde en su propio turno.

El [banco de servicios Q35](SERVICIOS.md) prueba dos canales creados y
retirados por un gestor. El prestamo de pagina dura lo que el canal.
Solo el gestor escribe y cada trabajador lee su pagina en su turno.

El [canal de entrada Q35](../Dispositivos/ENTRADA-IPC.md) ya tiene evidencia `qemu` con
dos clientes fijos, buzon de una palabra, turnos xAPIC, cancelacion
entre procesos por handle, retirada y un reinicio del emisor. Admite
[una espera por extremo y 64 envios por tanda](../Dispositivos/ENTRADA-IPC.md#dos-esperas-y-cuotas).
Los dos plazos HPET son independientes. El emisor puede agotar su
espera sin que el mensaje se duplique. La tabla de registros y los
limites de la sonda son locales.
La entrega directa, los canales dinamicos y los plazos elegibles que
se describen a continuacion quedan fuera de esa prueba.

Estado del contrato general `diseno`. Esta propuesta conserva las dos llamadas de
[Remastered](../ABI.md). No cambia el ELF, el perfil PEER ni el WAIT
exclusivo del driver USB. Los nombres simbolicos de operacion y error
no reservan numeros en la ABI vigente.

## Primer consumidor y limite de confianza

Un proceso Rust produce eventos de teclado y otro los recibe. Empezar
con eventos sinteticos y dos clientes aislados en un BSP. Sustituir al
productor por el servicio xHCI solo tras separar sus marcos y demostrar
el progreso de IRQ y temporizador en el mismo perfil.

Ring 0 guarda una palabra, el estado del canal, los extremos y las
esperas. Desconoce el formato de la tecla. Ring 3 define el formato,
comprueba los datos y decide el foco. Tener permiso de envio identifica
la fuente autorizada para ese canal. No demuestra que su contenido sea
correcto ni que el emisor tenga permisos sobre otro recurso.

El primer canal se crea al arrancar. Un productor, un consumidor,
un sentido, una palabra pendiente y como maximo una espera por extremo.
El HOST declara los dos extremos y sus limites.
Ring 0 comprueba que los extremos pertenecen a instancias distintas
y que ambas estan vivas. No existe apertura por nombre, concesion por
PID, delegacion, herencia ni transferencia de handles como datos.
Si se necesita respuesta se presupuesta otro canal de sentido inverso.

## Operaciones propuestas

Los cuatro registros de entrada son valores completos de 64 bits.
El plazo usa la unidad y la cota del perfil de tiempo aprobado.
Cero consulta de inmediato. No existe espera infinita en este canal.

| Entrada RAX, RDI, RSI, RDX | Derecho y objeto | Exito RAX, RDX |
|---|---|---|
| `1, tx, SEND, word` | SEND en el extremo emisor | `0, 0` al aceptar una palabra |
| `0, rx, plazo, 0` | RECEIVE en el extremo receptor | `0, word` al consumir una palabra |
| `0, tx, plazo, 0` | WAIT_SPACE en el extremo emisor | `0, 0` si puede reintentar el envio |

El tipo del objeto distingue este WAIT de la consulta de un evento.
Una palabra cero es valida. El estado de ocupacion es independiente
del contenido. El dato se usa como valor opaco, nunca como puntero,
indice de tabla, operacion del kernel o autorizacion implicita.
Un consumidor no debe usar un campo del mensaje para elegir libremente
uno de sus propios handles sobre el que actuar en nombre del emisor.

Conservar `unknown_call` para selectores desconocidos, `denied` para
autoridad ausente o retirada, `invalid_argument` para un argumento
fuera del contrato y `timeout` para una espera vencida o consulta sin
resultado. Se propone `would_block` para SEND con buzon lleno. Fijar
su valor y el de SEND en una revision del ABI antes de implementarlos.
Todo error devuelve RDX a cero. No devolver direcciones, metadatos
privados ni indicadores de existencia de objetos ajenos.

## Reglas de ejecucion

1. Validar selector, marco de entrada y destino de retorno. Resolver
   el token completo en estado supervisor del contexto en ejecucion.
   Comprobar slot, tipo, instancia, generacion, extremo, derechos
   exactos, operacion y argumentos antes de modificar el canal.
   Aplicar [INVOKE](../INVOKE.md) tambien a la entrega directa.
2. Serializar cambios del canal, registro de espera, vencimiento y
   retirada en el BSP. No ceder la CPU entre la comprobacion de la
   condicion y el registro de la espera. Coordinar el temporizador y
   revisar condicion y plazo antes de dormir. No mantener la seccion
   critica durante el sueno. Declarar instrucciones y coste maximo.
3. Cada espera termina una sola vez. Resolver primero una retirada ya
   publicada. Si el tiempo transcurrido alcanza el plazo antes de
   comprometer la entrega, vence la espera. Un envio posterior puede
   quedar en el buzon si el canal sigue abierto. No cambiar el resultado
   ya publicado de una espera.
4. Para despertar a otro contexto comprobar la instancia esperada,
   vigencia, estado de la espera y marco supervisor de destino. Publicar
   resultado y estado antes de ponerlo en READY. Nunca escribir a traves
   de una direccion aportada por el otro extremo.
5. Mantener la cuota de CPU del planificador. Despertar a un receptor
   no concede un turno ilimitado ni obliga a saltar directamente a el.
   Si falla la validacion, contener el fallo sin devolver datos al
   contexto equivocado. Sin asignacion de memoria por mensaje.

| Estado previo | Solicitud valida | Resultado y estado posterior |
|---|---|---|
| Vacio | SEND sin receptor dormido | Guardar la palabra y marcar lleno. |
| Vacio | WAIT de recepcion | Consultar o registrar espera con plazo. |
| Receptor esperando | SEND antes del plazo | Completar WAIT una vez y despertar. A pasa por el buzon y B escribe directamente en el marco validado. El buzon queda vacio. |
| Lleno | SEND | Devolver `would_block`. Conservar la primera palabra intacta. |
| Lleno | WAIT de espacio | Consultar o registrar espera con plazo. El mensaje sigue intacto. |
| Lleno | WAIT de recepcion | Devolver la palabra, limpiar el buzon y despertar al emisor si procede. |
| Vacio | WAIT de espacio | Exito inmediato. Esta operacion no envia datos. |
| Abierto | Retirada o muerte de un extremo | Cerrar ambos extremos, cancelar esperas pendientes con `denied`, descartar y limpiar la palabra sin entregar. |
| Cerrado | Cualquier uso anterior | `denied`. Solo un canal nuevo puede comunicar instancias nuevas. |

SEND confirma aceptacion. El procesamiento por una aplicacion requiere
su propio acuse si el protocolo lo exige. Una retirada no recupera un
valor ya entregado. Probar la carrera de cierre a ambos lados de ese
punto. Evitar reintentos ciegos tras un exito.

## Ejemplo de presion y recuperacion

1. El servicio envia pulsacion. El receptor todavia no espera y la
   palabra queda pendiente.
2. Enviar liberacion devuelve `would_block`. El productor conserva la
   liberacion en Ring 3 y espera espacio con plazo. No sobrescribe la
   pulsacion ni reintenta en bucle.
3. El consumidor recibe la pulsacion y deja sitio. El productor reintenta
   la liberacion. El siguiente WAIT del consumidor la recibe una vez.
4. Repetir matando al productor antes del reintento. El canal se cierra.
   El consumidor borra el estado retenido de esa fuente y sintetiza
   liberaciones. La nueva instancia recibe tokens de generacion distinta.

En la integracion con USB, acotar las reservas locales y los plazos
para seguir atendiendo el dispositivo. Si se agota esa reserva, publicar
perdida y resincronizar la fuente o cerrar la sesion de forma observable.
No perder silenciosamente transiciones de botones o teclas. Probar un
consumidor detenido mientras el otro dispositivo sigue produciendo datos.

## Rendimiento y evolucion

| Variante | Que se compara | Riesgo que debe cubrir la prueba |
|---|---|---|
| A. Buzon | Copiar una palabra al estado supervisor y consumirla en WAIT. Referencia inicial. | Reintentos, saturacion y despertares perdidos. |
| B. Entrega directa | Con receptor bloqueado, depositar el resultado en su marco. Comparar con A bajo la misma carga. | Retorno ajeno, plazo justo al entregar, falta de progreso de un tercero. |
| C. Lotes en Ring 3 | Para flujos grandes, amortizar una notificacion entre varios elementos. | Indices manipulados, datos que cambian durante lectura, memoria retenida o retirada. |

Implementar la variante A primero. Para B conservar las mismas validaciones y el
mismo resultado observable. Elegir B solo si mejora las medidas y cabe
en el presupuesto. El canal inicial no requiere mapear datos entre
procesos. Los ocho bytes de carga util no incluyen metadatos, registros
salvados, concesiones ni alineacion. Medir el incremento real del ELF
y de RAM antes de admitirlo.

Para evaluar C usar un productor y un consumidor por anillo. Separar
las paginas donde escribe cada uno y limitar la lectura del otro a las
regiones autorizadas. Definir orden de publicacion, lectura, confirmacion
y reutilizacion. Acotar indices, longitudes y aritmetica al cruzar el
final del anillo. Tratar al otro extremo como no confiable. Si puede
alterar datos despues de validarlos, usar una copia privada validada o
retirarle la escritura antes de consumirlos. Probar revocacion y ausencia
de alias antes de reciclar. Una notificacion puede agrupar trabajo, por
lo que el receptor comprueba de nuevo la cola antes de dormir.

### Banco de aceptacion propuesto

- **Autoridad.** Cero, bits altos, token de evento o USB, extremo
  invertido, instancia ajena, derecho adicional, RDX reservado, operacion
  desconocida, handle retirado y generacion agotada. Verificar que cada
  rechazo conserva buzon y esperas y limpia los registros de salida.
- **Progreso.** Enviar antes de WAIT, al registrar la espera, al vencer y
  despues. Probar cero y todos los bits a uno como datos, receptor lento,
  emisor en bucle, cancelacion y muerte de ambos extremos por separado.
  Contrastar el orden con una secuencia conocida en Ring 3. Contabilizar
  aceptados como entregados, pendientes o descartados por cierre.
- **Coste.** Registrar maquina, huellas, reloj, calentamiento, semillas,
  repeticiones y muestras. Fijar la misma carga para A y B. Separar
  latencia de entrega de ida y vuelta con dos canales. Informar p50, p95,
  p99, maximo, mensajes/s, ticks por mensaje, cambios de contexto,
  llamadas, tiempo bloqueado, rechazos, bytes por canal y CPU en reposo.
  No convertir ticks en tiempo sin calibracion ni usar QEMU como medida
  del Ryzen. Aplicar [SEMAFOROS](../SEMAFOROS.md) a potencia y temperatura.
- **Decision.** Rojo ante fuga, duplicado, corrupcion, espera perdida,
  progreso bloqueado o exceso de recursos. Amarillo mientras falten
  medidas comparables. Verde solo para un perfil con verificador,
  pruebas positivas y adversas y coste documentado. Cualquier mejora
  de rendimiento queda supeditada a los mismos controles de autoridad.
