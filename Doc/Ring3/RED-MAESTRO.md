# RED MAESTRO / BMO-X2_R

Estado: **DISENO (no implementado)**. Decision 2026-12-27. Ruta de
producto Ring 3, independiente de la version integrada de Ring 0.
La puerta permanece en WAIT=0 e INVOKE=1. No se modifica el CORE, se
abre un puerto, ni se instala un driver o concede DMA por este documento.

## 1. Objetivo y limite de confianza

Conservar interoperabilidad con Ethernet/IP/TCP/UDP/HTTP/TLS, mientras
BMO decide localmente la autoridad de cada servicio. RED MAESTRO no es
un segundo Ring 0: es un servicio de coordinacion en Ring 3. No tiene
root, no puede concederse recursos y no interpreta datos remotos como
ordenes privilegiadas. El nombre no modifica su nivel de autoridad.

La politica no depende de que el atacante desconozca BMO. Un cliente
HTTP valido, una conexion cifrada y una peticion autenticada no equivalen
a un permiso sobre memoria, PCI, disco o procesos. Un error en un parser
no debe propagarse a otros dominios. Esta es una propiedad por demostrar,
no una afirmacion de inmunidad.

Referencias internas: [ABI](../ABI.md), [INVOKE](../INVOKE.md),
[guardianes](../GUARDIANES.md), [Rule-RING0](../Rule-RING0.md),
[Rule-RING3](../Rule-RING3.md), [IPC](IPC.md), [drivers](../Dispositivos/DRIVERS-RING3.md)
y [cierre integrado](../Arquitectura/CIERRE-V1.md).

## 2. Separar por objeto, no por hilo obligatorio

| Modulo propuesto (Ring 3) | Dueno exclusivo del estado | Salida / limite |
|---|---|---|
| NIC/RX-TX | Descriptores, cola y buffers de una NIC concedida | Tramas acotadas; sin tablas de otros drivers |
| LINK/IP | Validacion Ethernet, IP, rutas y vecinos | Datagramas delimitados; rechaza formatos desconocidos |
| TRANSPORT | TCP, UDP, flujos y retransmisiones; QUIC en fase posterior | Flujo ordenado o datagrama; cuotas de estado y tiempos |
| CRYPTO/TLS | Sesiones, certificados y claves locales | Bytes autenticados de la sesion; no concede permisos BMO |
| HTTP/ADAPTER | Parser independiente por version y ensamblaje del mensaje | Solicitud canonica acotada y sin autoridad |
| POLICY/SECURITY | Registro local de servicios, identidad, permisos y cuotas | Decision autorizada de alcance minimo, denegacion o caducidad |
| BRIDGE | Traduccion de la solicitud admitida a una operacion local tipada | Mensaje IPC al servicio y, solo si procede, INVOKE con capacidad local |
| SERVICE | Estado de negocio del servicio destinatario | Resultado tipado, nunca puntero u objeto privilegiado |
| MASTER | Plan de colas, creditos y asignacion de trabajo | Ordena trabajo; no crea ni amplia capacidades |
| GUARDIAN | Observacion, revocacion solicitada, auditoria y recuperacion | Recibo y alarma; Ring 0 verifica las bajas efectivas |

Las flechas del plano de datos: NIC -> LINK/IP -> TRANSPORT -> CRYPTO
(si procede) -> HTTP -> POLICY -> BRIDGE -> SERVICE. La respuesta
recorre la ruta inversa mediante un serializador de la version negociada.
MASTER es plano de control, GUARDIAN observa y contiene. Ningun modulo
necesita llamar a todos los anteriores ni repetirse por cada byte. Separar
propiedad y contratos antes de decidir cuantos procesos e hilos arrancan.
No suponer aislamiento de procesos cuando el primer banco sea HOST.

## 3. HTTP y el puente propio

El [codec Rust + REDZ](../../ring3/network/http/README.md) existe como
RED-0 parcial HOST. HTTP/1.1 origin-form y framing HTTP/2/3 se prueban
por separado; sin conexiones reales, TLS, HPACK ni QPACK completos.
El [banco RED-QEMU](RED-QEMU.md) ejecuta HTTP/REDZ en CPL3 con fixture
local y cero NIC; la pagina simple de Brave queda como etapa posterior.

HTTP/1.1 separa linea inicial, cabeceras, linea vacia y cuerpo opcional.
Una solicitud no es un paquete Ethernet, ni un segmento TCP; puede llegar
fragmentada o junto con otras. El parser conserva estado parcial, delimita
el mensaje con las reglas del protocolo y entrega solo datos completos
o bloques de cuerpo sujetos a credito. La linea inicial contiene metodo,
objetivo y version. El numero de campos y el tamano son variables.

HTTP/2 usa tramas binarias, compresion de cabeceras y multiplexacion sobre
una conexion TCP; HTTP/3 usa QUIC sobre UDP con TLS 1.3 integrado. No forzar
HTTP/2 o HTTP/3 por el parser de HTTP/1.1. Los adaptadores deben converger
en un contrato de solicitud y respuesta, no en los mismos bytes de red.
HTTP sin TLS no se admite para servicios sensibles; el primer banco usa
solo vectores sinteticos locales, sin escuchar.

El parser rechaza delimitacion ambigua, longitudes contradictorias,
overflow de enteros, campos invalidos y datos truncados. No adivinar ni
normalizar dos veces. El adaptador entrega una sola representacion
canonica a POLICY y el servicio usa la misma interpretacion. No aceptar
un host, identidad, derecho, ruta fisica o token privilegiado por una
cabecera. Metodos y rutas permitidas se declaran localmente por servicio.
Los cuerpos se entregan como datos, no como instrucciones del MASTER.
No ejecutar shell, cargar codigo, resolver rutas arbitrarias del HOST,
ni mapear HTTP directamente a una syscall.

Contrato **propuesto**, sin asignar numeros de operaciones en el ABI:

| Campo interno | Invariante |
|---|---|
| version, message_kind | Enumeraciones cerradas; desconocido se rechaza |
| ingress_id, connection_id, stream_id, sequence | Identidad local no elegida por el remoto |
| generation, policy_epoch, expiry | Vigencia y cancelacion; datos antiguos no reutilizables |
| service_id, operation_class | Seleccion por tabla local exacta; permite solo lo declarado |
| principal_ref | Resultado del autenticador local, no texto enviado por el cliente |
| payload_ref, length, budget | Prestamo local acotado, no direccion fisica; rangos cotejados |
| status, response_ref | Referencia de resultado local; errores no exponen datos de otros contextos |

Un id de conexion no es un handle del kernel. Solo un BRIDGE que tenga
la capacidad concedida en su propio contexto puede usar INVOKE; los
derechos, tipo, objeto, generacion y argumentos los verifica Ring 0.
No inventar operaciones de ABI ni serializar handles a la red.
Una revision de politica invalida futuros usos; una concesion en curso
se retira segun el contrato verificado del recurso.

## 4. Ciberseguridad de red por diseno

[REDZ](../../REDZ/README.md) es el lenguaje de politica propio, con
compilador Rust, tabla binaria, verificador y adaptador comprobados en
HOST. Es independiente de HTTP y todavia no impone autoridad real en BMO.

- Denegacion por defecto de entrada, salida, reenvio y administracion.
  El cliente de Internet y el servidor son roles separados. Un perfil
  local explicito admite solo los destinos o servicios necesarios.
- Identidad por instancia y nivel de servicio, no por direccion IP.
  Separar autenticacion de autorizacion. El servicio no hereda secretos,
  permisos de otro proceso ni propiedad de la NIC.
- Minimizar superficie: no habilitar escucha, descubrimiento, routing,
  administracion remota o forwarding por defecto. Administracion local
  con capacidad separada de datos; si se necesita remota, perfil y
  autorizacion separados, autenticacion fuerte y auditoria.
- TLS con implementacion madura y revisada, no criptografia propia.
  Validar certificados, identidad, reloj, entropia y almacenamiento de
  claves antes de habilitar HTTPS; si falta soporte, permanecer cerrado.
  No reenviar secretos a telemetria ni aceptar downgrade de configuracion.
- Limitar estado y memoria por conexion, servicio, interfaz y sistema.
  Aplicar backpressure temprano, plazos monotonicamente medidos y
  fairness; los descartes y los cierres tienen contadores.
- Datos no ejecutables, pilas privadas, fronteras W^X y aislamiento
  comprobado. El codigo Rust nuevo debe preferir no_std, tipos estrechos,
  aritmetica comprobada y prohibicion de unsafe en el analizador.
  La dependencia que requiera unsafe se delimita y revisa aparte.
- Auditar metadatos minimos: incidente, instancia, razon, bytes,
  generacion y resultado. No guardar credenciales ni cuerpos por defecto.
  Los datos de red no son instrucciones para herramientas de IA.
- Evitar que una decision de alto nivel se transforme en acceso libre.
  Nada de excepciones por localhost, identidad MASTER, gestor o puerto.
  Guardias independientes del servicio; el fallo del coordinador no
  equivale a admitir trafico.

## 5. Maestro: rendimiento y contrapresion

Usar colas acotadas y lotes pequenos; preservar orden por flujo y
serializar el estado que exige continuidad. Flujos independientes
pueden usar distintos workers si hay presupuesto real. Medir antes
de repartir trabajo: no activar los doce hilos por defecto ni migrar
un flujo caliente en cada paquete. Separar control y datos; reservar
creditos de control para cancelacion, cierre, auditoria y recuperacion.
Conservar afinidad de flujo cuando aporte localidad y evitar false
sharing. Sin trabajo, WAIT, no polling infinito ni busy-spin.

Un permiso se valida antes de publicar una cola; cada bloque verifica
propietario, tipo, rango, generacion y limites. Cachear decisiones
solo para el alcance y epoca exactos; revocacion invalida la cache.
Una via rapida evita parseo y copias redundantes, nunca las comprobaciones
del recurso. Zero-copy solo si se demuestra propiedad, vida y retirada;
usar copias acotadas como ruta segura mientras falte esa prueba.

Presupuesto inicial **solo de laboratorio HOST**, parametrizable y
no vinculante para metal ni CORE:

| Recurso | Limite inicial |
|---|---:|
| conexiones activas | 8 |
| linea inicial HTTP/1.1 | 8 KiB |
| cabeceras totales | 32 KiB / 64 campos |
| cuerpo pendiente por flujo | 64 KiB, streaming con creditos |
| descriptores RX/TX | 64 por direccion |
| bloque maximo del banco | 4 KiB |
| payload RX/TX total | 512 KiB |
| cuerpos pendientes totales | 512 KiB (8 x 64 KiB) |
| presupuesto de datos del banco | 2 MiB (incluye metadatos y las dos partidas anteriores) |

No reservar estas cifras en Ring 0 ni asumir que constituyen el
presupuesto de produccion. Contabilidad de memoria completa antes de
arrancar; rechazar si no caben pilas, colas y tablas. Cero crecimiento
sin limite, cero bucles sin progreso, cero colas ilimitadas. TLS/QUIC
necesitan un presupuesto separado antes de incorporarse.

## 6. Frontera privilegiada y falla

La NIC es PCI y potencialmente puede hacer DMA, aunque HTTP no entre
en CPL0. El driver Ring 3 pide solo su MMIO, IRQ, memoria y DMA de una
rama aislada o bajo propiedad exclusiva comprobada. Ring 0 conserva
autoridad de IOMMU y tablas CPU, entrega en limites medidos y revoca.
No usar la reserva DTE de SONDA 19 como permiso, ni el observador Rust
de SONDA 20 como prueba de red. No activar NIC fisica hasta las pruebas
pertinentes de 0.2, 0.3, 0.4 e integracion.

Estado propuesto por instancia: CLOSED -> ADMITTED -> ACTIVE ->
DRAINING -> REVOKED -> CLOSED. Ante error: bloquear nuevas entradas,
cancelar esperas, detener produccion, retirar accesos de CPU y dispositivo,
enmascarar IRQ y esperar recibos vigentes de drenaje e invalidacion
segun la frontera comprobada. Sin acuse, cuarentena sin reutilizar
memoria ni restaurar permisos. El siguiente arranque de servicio
requiere una nueva identidad y concesion autorizada. Sin red real en
el primer banco, esta secuencia se modela y no acredita DMA fisica.

## 7. Etapas y pruebas de salida

| Fase independiente | Evidencia positiva | Control negativo |
|---|---|---|
| RED-0 (HOST) | Parser puro con bloques sinteticos, contrato tipado, limites y salida canonica reproducible | Entradas fragmentadas, truncadas, limites exactos y excedidos, entero imposible, mensajes ambiguos |
| RED-1 (HOST) | Maestro, colas, creditos, cancelacion y policy epoch | Cola saturada, permiso ajeno, revision de politica, id caducado, respuesta duplicada, servicio detenido |
| RED-2 (QEMU sin NIC externa) | Dos dominios Ring 3, WAIT e INVOKE acotados, continuidad de otro servicio | Solicitudes denegadas, parser falla, cancelacion y permisos obsoletos |
| RED-3 (QEMU NIC virtual aislada) | Perfil NIC propio, IRQ/DMA y retirada en una sola imagen, sin acceso de la red de HOST | Dispositivo sin exclusividad, acuse ausente, fallo durante carga |
| RED-4 (QEMU red cerrada) | TCP/IP, cliente-servidor local, HTTPS autenticado si completo el soporte | Certificado o identidad invalidos, desconexion, agotamiento de cuota y reinicio |
| RED-5 (METAL) | Inventario NIC y grupo, perfil exacto, arranque frio repetible, retirada y recuperacion | Fallo simultaneo sin tocar otros dominios, ausencia de recibo, falta de IRQ |
| RED-6 (producto) | Solo protocolos completados, latencia y rendimiento sostenido medidos | Prueba de carga autorizada, revocacion y regresion de frontera |

RED-0 y RED-1 no usan sockets ni datos externos. RED-2 es un perfil
desechable sin red, discos fisicos, passthrough o credenciales.
En RED-3/4 solo red virtual cerrada, sin puente a LAN ni NAT a Internet;
nada de probar sistemas ajenos. Las pruebas en METAL requieren
autorizacion, inventario y evidencia del perfil que se instala. Una
auditoria automatizada solo revisa objetivos propios dentro de ese
laboratorio, sin conceder al auditor autoridad sobre HOST o Ring 0.

Metricas: bytes RX/RW del CORE antes/despues, RAM por instancia,
CPU ocupada y en reposo, copias, bytes por segundo, p50/p95/p99 de
latencia, maxima cola, errores, descartes, equidad entre flujos,
tiempo de revocacion y recursos recuperados. Verificar hashes, casos
reproducibles y controles negativos. No inferir rendimiento fisico
de HOST o QEMU. No promover a 0.2, 0.3, 0.4 o 1.0 con este plan.
El estado de RED y el cierre integrado se registran por separado.

## 8. Referencias de protocolo

- [RFC 9110 HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html)
- [RFC 9112 HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112.html)
- [RFC 9113 HTTP/2](https://www.rfc-editor.org/rfc/rfc9113.html)
- [RFC 9114 HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html)
- [RFC 9846 TLS 1.3](https://www.rfc-editor.org/info/rfc9846) (reemplaza 8446)
- [RFC 9852 TLS 1.3 en protocolos nuevos](https://www.rfc-editor.org/info/rfc9852)
- [Matriz REDZ HTTP y carril incremental](../../REDZ/http/RULES.md)

Las referencias fijan interoperabilidad, no conceden recursos ni
prueban BMO. SUPER GRAFO debe mapear estas dependencias locales
y relacionar cada contrato, fuente futura y prueba antes de promover.
