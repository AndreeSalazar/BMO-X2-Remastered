# BMO RED-0 / Motor HTTP Rust

**Estado HOST**: parser, framing y adaptador local REDZ. No hay sockets,
NIC, TCP/IP, TLS, DNS ni servidor real. No es conformidad completa de
HTTP/1.1, HTTP/2 o HTTP/3. La biblioteca no_std forbid(unsafe_code)
compila para x86_64-unknown-none; todavia no se enlaza en CORE.

## Normas y cobertura

| Norma | Cubierto por este banco | Pendiente |
|---|---|---|
| [RFC 9110](https://www.rfc-editor.org/info/rfc9110/) | Metodo, objetivo, host, status y respuesta a HEAD | Semantica completa, autenticacion, caches, rangos, negociacion, redirects y extensiones |
| [RFC 9112](https://www.rfc-editor.org/info/rfc9112/) | Origin-form HTTP/1.1, OPTIONS *, CRLF, campos, cuerpo fijo/chunked, extensiones chunk, trailers restringidos, cierre, respuesta sintetica | Proxy/absolute/authority-form, HTTP/1.0, compresion de transferencia, trailer general, persistencia de transporte, streaming incremental |
| [RFC 9931](https://www.rfc-editor.org/info/rfc9931/) (marzo 2026) | Rechazar Upgrade, CONNECT y 101 en el perfil inicial; no reinterpretar bytes sobrantes | Transiciones de protocolos autorizadas, con estado y requisitos de seguridad completos |
| [RFC 9113](https://www.rfc-editor.org/info/rfc9113/) | Prefijo 9 B, longitud, tipo, flags, stream ID; validacion local de DATA/HEADERS/PRIORITY/RST/SETTINGS/PUSH/PING/GOAWAY/WINDOW_UPDATE/CONTINUATION | Prefacio, direccion y ciclo de vida de streams, HPACK, orden de CONTINUATION, flow control, negociacion, cliente/servidor |
| [RFC 7541](https://www.rfc-editor.org/info/rfc7541/) | Referenciado | HPACK completo |
| [RFC 9114](https://www.rfc-editor.org/info/rfc9114/) | Limites de tramas, primer SETTINGS de control, duplicados, IDs reservados y controles elementales | Estado/rol de streams y solicitudes, push, QPACK, transporte QUIC |
| [RFC 9204](https://www.rfc-editor.org/rfc/rfc9204.html) | Referenciado | QPACK completo |
| [RFC 9000](https://www.rfc-editor.org/info/rfc9000/) | Enteros varint 1/2/4/8 bytes (hasta 62 bits) | QUIC v1, estados, streams y flow control |
| [RFC 9001](https://www.rfc-editor.org/rfc/rfc9001.html), [RFC 9002](https://www.rfc-editor.org/rfc/rfc9002.html), [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html) | Referencias | TLS/QUIC autenticado, retransmision y congestion |

Perfil HTTP/1.1 intencionalmente estricto: se deniegan longitudes
repetidas incluso iguales, TE+CL ambiguos, obs-fold, Upgrade,
CONNECT, campos invalidos, target ambiguo o no origin-form,
fragmentos de URI, cabeceras sin Host, codificaciones no admitidas.
El parser no hace DNS ni normaliza el target; la ruta local debe usar
exactamente la representacion aceptada. Trailers Digest/Content-Digest/
Repr-Digest se conservan aparte, nunca se fusionan ni se interpretan
como comprobacion criptografica. Las extensiones chunk validan sintaxis
y se ignoran. No tratar HTTP/2/3 como aceptados por haber leido su
framing; no hay API que los abra en el adaptador REDZ actual.

## Cooperacion Rust + REDZ

```text
Politica .redz --redzc--> binario REDZ (solicitud)
        + techo local independiente -> RustBridge / sesion admitida
        + contexto local autentico -> cuota antes de parsear
        -> HTTP Rust -> ruta ligada al servicio, host, metodo, target,
                        maximo de cuerpo -> manejador Rust
        -> resultado local / cierre logico
```

El [lenguaje REDZ](../../../REDZ/README.md) es una dependencia local,
no un cambio al ABI ni una autoridad de red. HttpIngress liga una
ruta registrada al cargar el perfil, no acepta rutas enviadas por el
cliente ni codigos de privilegios. Solo ingress TCP. Cobrar bytes antes
de parsear; un error de framing o ruta cierra logica de sesion; una
denegacion de identidad/cuota/epoca no llega al parser. Connection: close
retira la sesion logica. La muestra acepta un mensaje completo y rechaza
bytes extra; el codec h1 puede delimitar mensajes consecutivos pero el
adaptador no transporta pipeline. Un error de aplicacion no devuelve
credito. No se demostro drenaje de socket, aislamiento de servicios ni
autoridad real: el contexto, el techo y reloj los suministra el servicio
local de confianza. Sin privilegios de INVOKE fabricados.

## Presupuesto inicial

- linea inicial 8192 B; cabeceras completas 32768 B y hasta 64 campos.
- cuerpo 65536 B y hasta 256 chunks; linea chunk 1024 B; trailers 4096 B;
  wire chunk total 131072 B, sin reservar paginas en Ring 0.
- H2 maximo negociado 16384..16777215 B, decodificador sin copias.
- H3 presupuesto de trama dado por el llamante; SETTINGS hasta 64 IDs.
  No se asigna memoria para una longitud remota. Los codecs puros operan
  sobre slices ya acotados; son sin heap, no un gestor de memoria TCP.
- Parser de mensaje completo, prefijos pueden devolver NeedMore; falta
  ensamblador incremental con presupuesto por flujo. No reanalizar
  infinitamente los prefijos de una conexion real.

## Evidencia y reproduccion

```powershell
cargo test --manifest-path ring3/Cargo.toml -p bmo-red-http --offline
cargo clippy --manifest-path ring3/Cargo.toml -p bmo-red-http --offline --all-targets -- -D warnings
cargo build --manifest-path ring3/Cargo.toml -p bmo-red-http --lib --target x86_64-unknown-none --release --offline
```

[Informe HOST](../../../Reports/red-http-host.json): 28 tests (14 HTTP/1,
7 framing HTTP/2/3, 7 REDZ), 8192 vectores sinteticos deterministas en
dos pruebas, negativos para cada prefijo de tres mensajes, limites y
rutas. El workspace de Ring 3 se prueba aparte; el crate REDZ tiene sus
24 pruebas propias. No concluye interoperabilidad con Brave, Internet
ni certificacion de seguridad. El [banco CPL3 QEMU independiente](../../../Doc/Ring3/RED-QEMU.md)
verifica seis controles HTTP/REDZ y tres rechazos en cinco arranques.
Siguiente: NIC virtual aislada; no abrir red fisica ni HTTP de administracion.
