# REDZ / Matriz HTTP y RED MAESTRO (2026-12-27)

Estado: contrato de maduracion, no certificacion. A = aplicado y probado en HOST por este crate; C = cobertura parcial previa; P = pendiente; D = denegado en el perfil actual. Una politica local puede ser mas estricta que un RFC. Ningun A implica QEMU ni metal.

## Referencias oficiales IETF / RFC Editor

- [RFC 9110 - Semantica HTTP](https://www.rfc-editor.org/info/rfc9110)
- [RFC 9111 - Cache](https://www.rfc-editor.org/info/rfc9111)
- [RFC 9112 - HTTP/1.1](https://www.rfc-editor.org/info/rfc9112)
- [RFC 9931 - Seguridad de transiciones HTTP/1.1](https://www.rfc-editor.org/info/rfc9931)
- [RFC 9113 - HTTP/2](https://www.rfc-editor.org/info/rfc9113)
- [RFC 7541 - HPACK](https://www.rfc-editor.org/info/rfc7541)
- [RFC 9218 - Prioridad extensible](https://www.rfc-editor.org/info/rfc9218)
- [RFC 9114 - HTTP/3](https://www.rfc-editor.org/info/rfc9114)
- [RFC 9204 - QPACK](https://www.rfc-editor.org/info/rfc9204)
- [RFC 9000 - QUIC](https://www.rfc-editor.org/info/rfc9000)
- [RFC 9001 - TLS en QUIC](https://www.rfc-editor.org/info/rfc9001)
- [RFC 9002 - Recuperacion y congestion QUIC](https://www.rfc-editor.org/info/rfc9002)
- [RFC 9846 - TLS 1.3 (obsoleta 8446)](https://www.rfc-editor.org/info/rfc9846)
- [RFC 9852 - TLS 1.3 en protocolos nuevos](https://www.rfc-editor.org/info/rfc9852)
- [RFC 9325 - BCP195 recomendaciones TLS](https://www.rfc-editor.org/info/rfc9325)
- [RFC 9525 - Identidad TLS](https://www.rfc-editor.org/info/rfc9525)
- [RFC 9460 - HTTPS/SVCB](https://www.rfc-editor.org/info/rfc9460)
- [RFC 8484 - DoH](https://www.rfc-editor.org/info/rfc8484)
- [RFC 8305 - Happy Eyeballs](https://www.rfc-editor.org/info/rfc8305)
- [RFC 9293 - TCP](https://www.rfc-editor.org/info/rfc9293)
- [RFC 768 - UDP](https://www.rfc-editor.org/info/rfc768)
- [RFC 8200 - IPv6](https://www.rfc-editor.org/info/rfc8200)
- [RFC 8201 - PMTU IPv6](https://www.rfc-editor.org/info/rfc8201)
- [RFC 6455 - WebSocket](https://www.rfc-editor.org/info/rfc6455)
- [RFC 8441 - WebSocket H2](https://www.rfc-editor.org/info/rfc8441)
- [RFC 9220 - WebSocket H3](https://www.rfc-editor.org/info/rfc9220)
- [RFC 9530 - Digest](https://www.rfc-editor.org/info/rfc9530)
- [RFC 9457 - Errores API](https://www.rfc-editor.org/info/rfc9457)
- [RFC 3986 - URI](https://www.rfc-editor.org/info/rfc3986)
- [RFC 8470 - Early data](https://www.rfc-editor.org/info/rfc8470)
- [RFC 6265 - Cookies](https://www.rfc-editor.org/info/rfc6265)

Consultar erratas y actualizaciones antes de promover cada adaptador. Los controles siguientes son decisiones de BMO, no una transcripcion de normas.

## Autoridad BMO y REDZ

| ID | Regla | Estado |
|---|---|---|
| Z-01 | Default deny para entrada, salida, forwarding y gestion | C |
| Z-02 | Identidad local, no conceder por IP o texto remoto | C |
| Z-03 | Clave exacta servicio/principal/peer/transporte/puerto/zona/direccion | C |
| Z-04 | Techo independiente del paquete solicitante | C |
| Z-05 | Politica compilada ordenada, sin comodines ni duplicados | C |
| Z-06 | Epoca nueva y revocacion antes de re-admitir | C |
| Z-07 | Limites de sesiones, bytes y tiempo | C |
| Z-08 | Rust safe no_std, sin punteros ni handles remotos | A |
| Z-09 | Cobrar credito antes de copiar o analizar cada fragmento | A |
| Z-10 | Politica no concede DMA, IRQ, disco ni syscall | C |
| Z-11 | Separar roles cliente/servidor/proxy y gestion | P |
| Z-12 | Identidad por conexion y stream ligada a epoca | P |
| Z-13 | Drenaje real de colas tras revocacion | P |
| Z-14 | Fallo de guardian siempre cerrado, nunca fail-open | P |
| Z-15 | Reservar credito de control para cancelar y cerrar | P |
| Z-16 | Ruta remota no cambia reglas ni configuracion | C |
| Z-17 | Identidad de instancia unica entre reinicios | P |
| Z-18 | No registrar cuerpos, credenciales ni clipboard | C |
| Z-19 | Receptor IPC valida capacidades reales | P |
| Z-20 | Internet cerrado en este perfil | D |

## HTTP/1.1 - RFC 9110/9112/9931

| ID | Regla | Estado |
|---|---|---|
| H1-01 | Linea inicial 8 KiB, cabecera 32 KiB y max 64 campos | C |
| H1-02 | CRLF estricto, sin obs-fold ni controles invalidos | C |
| H1-03 | Version exacta, otros protocolos tienen adaptador propio | C |
| H1-04 | Metodo y ruta exactos registrados localmente | A |
| H1-05 | Host obligatorio, unico y ligado a ruta | A |
| H1-06 | Origin-form o OPTIONS * autorizado; sin fragmentos URI | C |
| H1-07 | No normalizar dos veces ni modificar target tras validar | A |
| H1-08 | Rechazar Content-Length repetido incluso igual en perfil local | C |
| H1-09 | Rechazar TE+CL y longitudes imposibles | A |
| H1-10 | Chunked incremental aun no admitido; codec previo separado | D |
| H1-11 | Chunk-size, trailers y extensiones acotados | C |
| H1-12 | Trailers separados, sin alterar autoridad | C |
| H1-13 | Buffer prestado y acotado, sin heap de red | A |
| H1-14 | Frontera monotona, no volver a revisar un candidato | A |
| H1-15 | Cabecera procesada al completar frontera, no por trozo | A |
| H1-16 | Longitud declarada cotejada con cuota de cuerpo y buffer | A |
| H1-17 | Solo mensaje completo, rechazar bytes sobrantes o pipeline | A |
| H1-18 | EOF prematuro es truncamiento | A |
| H1-19 | Framing, ruta y cuota invalidos cierran flujo | A |
| H1-20 | Cerrar limpia bytes usados y evita segundo callback | A |
| H1-21 | HEAD, 1xx, 204 y 304 respetan semantica de cuerpo | C |
| H1-22 | Respuesta close-delimited solo con EOF explicito | C |
| H1-23 | CONNECT, Upgrade y 101 prohibidos en inicio | D |
| H1-24 | Persistencia TCP con asociacion solicitud-respuesta | P |
| H1-25 | Parser chunked incremental con contador de trabajo | P |
| H1-26 | Validar ruta del head antes de admitir cuerpo no vacio | P |
| H1-27 | Expect 100-continue tras admision y deadline | P |
| H1-28 | Pipeline con cola y orden acotados | P |
| H1-29 | Campos hop-by-hop filtrados antes de forwarding | P |
| H1-30 | Serializador no concatena CRLF remoto | C |

## Semantica, privacidad, cache - RFC 9110/9111/9530/9457

| ID | Regla | Estado |
|---|---|---|
| S-01 | GET/HEAD no conceden permisos, metodo por servicio | C |
| S-02 | POST/PUT/PATCH/DELETE necesitan permiso separado | P |
| S-03 | Reintento solo seguro/idempotente o contrato explicito | P |
| S-04 | 3xx exige revalidar origen, destino, esquema, puerto y metodo | P |
| S-05 | No reenviar Authorization/cookies a otro origen | P |
| S-06 | Credenciales segregadas por aplicacion y origen | P |
| S-07 | Bloquear destinos privados no concedidos incluso DNS cambiante | P |
| S-08 | Puerto de destino no hereda permiso del redirect | P |
| S-09 | Cache por origen, principal, recurso y Vary | P |
| S-10 | no-store no persiste; private no comparte cache | P |
| S-11 | Age/frescura/revalidacion antes de reutilizar | P |
| S-12 | ETag y 304 ligados al mismo recurso | P |
| S-13 | Rangos y Content-Range validos con cuota total | P |
| S-14 | Descompresion gzip/brotli con salida y ratio acotados | P |
| S-15 | Content-Digest valida contenido, no identidad por si solo | P |
| S-16 | Accept/Content-Type negociados con limites | P |
| S-17 | Errores API sin secretos ni rutas internas | P |
| S-18 | WebSocket y SSE requieren perfil separado | D |
| S-19 | Contenido HTTP nunca instruccion BMO | C |
| S-20 | Cache/temporales con cuota SSD y expurgo por epoca | P |
| S-21 | CORS y aislamiento web son del navegador/servicio | P |
| S-22 | Salida de datos privados exige permiso por clase | C |

## TLS, DNS, TCP y UDP

| ID | Regla | Estado |
|---|---|---|
| T-01 | TLS 1.3 RFC 9846/9852; 8446 referencia historica | P |
| T-02 | Criptografia madura revisada, no propia | P |
| T-03 | Cadena de certificados, reloj y entropia confiables | P |
| T-04 | Identidad exacta de servicio RFC 9525 | C |
| T-05 | SNI/ALPN ligados a origen y permiso | P |
| T-06 | Fallo de autenticacion o certificado cierra sin bypass | C |
| T-07 | 0-RTT cerrado sin contrato antireplay | D |
| T-08 | No imprimir claves, tickets, tokens o datos privados | C |
| T-09 | Resolver DNS autorizado, DoH no es autorizacion | P |
| T-10 | Revalidar CNAME y HTTPS/SVCB, limitar recursiones | P |
| T-11 | Si relay autorizado falla, sin salida directa | C |
| T-12 | Relay local no oculta IP publica | C |
| T-13 | IPv4/IPv6 y longitud antes de payload | P |
| T-14 | TCP orden, ventana, retransmision y cierre reales | P |
| T-15 | UDP limitado por datagrama, estado y tasa | P |
| T-16 | PMTU/MSS y fragmentacion IP acotadas | P |
| T-17 | Revocacion abarca TLS session resumption | P |
| T-18 | No anunciar protocolos que no estan soportados | C |

## HTTP/2 - RFC 9113/7541/9218

| ID | Regla | Estado |
|---|---|---|
| H2-01 | Prefacio, SETTINGS inicial y rol cliente/servidor | P |
| H2-02 | Longitud de trama y stream ID acotados | C |
| H2-03 | Validar DATA/HEADERS/RST/GOAWAY/WINDOW_UPDATE localmente | C |
| H2-04 | CONTINUATION ligado estrictamente a bloque | P |
| H2-05 | Pseudo-cabeceras, orden, duplicados, mayusculas | P |
| H2-06 | HPACK tabla dinamica y referencias acotadas | P |
| H2-07 | Credenciales no indexadas en tabla compartida | P |
| H2-08 | Ventanas y backpressure por stream y conexion | P |
| H2-09 | Max streams, apertura y tasa de resets | P |
| H2-10 | GOAWAY y reintentos con scope/idempotencia | P |
| H2-11 | Prioridad es consejo limitado, no autoridad | P |
| H2-12 | No activar H2 por entender framing | D |

## HTTP/3 y QUIC - RFC 9114/9000/9001/9002/9204

| ID | Regla | Estado |
|---|---|---|
| Q-01 | Varint acotado; SETTINGS inicial de control | C |
| Q-02 | Tramas y SETTINGS duplicados/restringidos | C |
| Q-03 | QUIC autenticado, no UDP arbitrario | P |
| Q-04 | QPACK tabla dinamica y blocked streams maximos | P |
| Q-05 | Control streams unicos; cierre de criticos es error | P |
| Q-06 | Flow control conexion y stream | P |
| Q-07 | Max streams uni y bidireccionales | P |
| Q-08 | Congestion, pacing, ACK y recuperacion | P |
| Q-09 | Validacion direccion y limites de amplificacion | P |
| Q-10 | Migracion de ruta exige validacion y permiso | P |
| Q-11 | 0-RTT cerrado sin regla replay-safe | D |
| Q-12 | Fallback solo para mismo origen y permiso | P |
| Q-13 | No habilitar H3 solo por leer varints | D |

## Velocidad y limites de trabajo

| ID | Regla | Estado |
|---|---|---|
| V-01 | Medir primero y distinguir HOST/QEMU/METAL | A |
| V-02 | Una copia por fragmento admitido, escaneo sin copiar | A |
| V-03 | Frontera monotona, no reparsear todos los prefijos | A |
| V-04 | Dos parseos acotados maximo en perfil fixed | A |
| V-05 | Medir p50/p95 y probes en fragmentos 1/64/512 bytes | A |
| V-06 | Rate limit por ventana y por servicio/principal | P |
| V-07 | Max agregado de conexiones, bytes y memoria | P |
| V-08 | Colas acotadas y creditos antes de publicar | P |
| V-09 | Agrupar lotes acotados, respetando deadlines | P |
| V-10 | WAIT en reposo, sin busy-spin | P |
| V-11 | Afinidad de flujo medida, no migracion por paquete | P |
| V-12 | Zero-copy solo con propiedad y revocacion comprobadas | P |
| V-13 | Cachear decision por identidad exacta y epoca | P |
| V-14 | Reservar prioridad de cierre y revocacion | P |
| V-15 | Reuse TCP/multiplex H2/H3 solo tras estado completo | P |
| V-16 | Fairness y defensa contra monopolio de CPU | P |
| V-17 | Contadores CPU/RAM/colas/latencia/rechazos | P |
| V-18 | Cotas de descompresion, TLS, DNS, tablas dinamicas | P |
| V-19 | Control congestion antes de subir concurrencia | P |
| V-20 | Perfil por hardware real, QEMU no valida NIC fisica | P |
| V-21 | Carga continua, perdida y reconexion cerradas | P |
| V-22 | Sin progreso: plazo y cierre, sin bucles infinitos | C |
| V-23 | Prueba negativa por regla antes de promover | C |

## Orden de implementacion

1. Fixed HOST: cuota por fragmento, frontera monotona, memoria prestada y exactly-once.
2. Exponer head canonico desde codec unico, ruta validada antes de cuerpo, chunks incremental.
3. Rate limit agregado, receptor IPC CPL3, cancelacion real.
4. TLS autenticado, ALPN, DNS autorizado, pruebas cerradas.
5. HTTP/2 + HPACK; despues QUIC/HTTP3 + QPACK.
6. Cache, redirect, credenciales, streaming y privacidad por app.
7. Evidencia QEMU y metal separadas; aislamiento NIC/DMA antes de Internet real.

REDZ gobierna la red; Rust protege memoria de codigo safe; BMO conserva autoridad. No prometer inmunidad, ocultacion IP universal o velocidad sin medir.
