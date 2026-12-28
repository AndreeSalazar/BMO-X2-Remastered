# REDZ Control 0.1.0 / protocolo de una palabra

Suite REDZ 0.5.0. Estado HOST y QEMU CPL3 aislado, sin red ni metal.
Compatible en tamano con el buzon de 64 bits del contrato BMO,
pero aun NO utiliza el IPC real de dos procesos: las observaciones de
endpoint de las pruebas son etiquetas locales sinteticas.
No modifica WAIT, INVOKE, los handles ni el CORE.

## Palabra little endian / valor u64

| Bits | Campo |
|---|---|
| 63..60 | version = 1 |
| 59..56 | operacion: 1 estado, 2 permitir, 3 bloquear, 4 revocar, 5 consultar |
| 55..48 | slot local exacto (255 solo estado/revocar) |
| 47..32 | secuencia por enlace, 1..65535 |
| 31..0 | epoca vigente, 1..4294967295 |

No contiene principal, PID, rol, handle, URL, puntero ni secreto.
El receptor autentica el canal y generacion de fuera de la palabra.
El propietario puede consultar, permitir, bloquear y revocar. El
navegador solo puede consultar un slot local con clase de dato recibida
de un clasificador confiable. Las mutaciones y probes requieren epoca
exacta; el propietario puede leer estado para resincronizar epoca.
Secuencias estrictamente consecutivas, rechazo de duplicados, saltos,
origen desconocido, version, operacion o slot invalidos. No envolver
los contadores: al agotarse se exige recrear el dominio de control.
El rechazo no avanza secuencia ni concede autoridad.

Respuesta: misma version, 4 bits de motivo, bitmap de ocho permisos
solo para propietario (cero en el navegador), secuencia y epoca.
El registro conserva auditoria acotada. AwaitRelay no equivale a una
conexion; requested_policy sigue siendo solicitud con techo independiente.
El protocolo no asigna capacidades reales, no confia en bytes remotos.
En la prueba, revocar el registro y el puente en el mismo paso invalida
la concesion antigua. El drenaje/invalidacion de sockets y DMA no se
ha demostrado. Los perfiles sin ruta no salen a Internet.

## Pruebas

```powershell
cargo test --manifest-path REDZ/control/Cargo.toml --locked --offline
cargo clippy --manifest-path REDZ/control/Cargo.toml --locked --offline --all-targets -- -D warnings
cargo build --manifest-path REDZ/control/Cargo.toml --locked --offline --lib --target x86_64-unknown-none --release
python -B -m tools.network.red_control_guest --review
```

Seis grupos HOST, mutacion de los 64 bits y agotamiento de 65535
secuencias. Tres arranques independientes QEMU (dos iguales y
negativos), sin NIC, con CPL3 y paginas acotadas.
Siguiente: enlazar observacion del endpoint con capacidad IPC real,
trabajador REDZ separado, y terminal/navegador como clientes; verificar
dos contextos, cancelacion y muerte de servicio. Solo despues conectar
TLS/transportes verificados. Consultar Reports/redz-control-guest.json.
