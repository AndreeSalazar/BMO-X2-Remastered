# REDZ perfiles 0.1.0 / navegacion por sitio

Estado HOST y QEMU CPL3 aislado, cero red real, no metal. No es un
cortafuegos integrado ni atribuye permisos al navegador por su nombre.

## Principio

Un perfil local agrupa origenes exactos por proposito: pagina, imagen,
video o API. Cada origen contiene una clave REDZ distinta (principal,
servicio, peer, transporte, puerto, direccion y zona), cuota y tiempo.
No hay wildcard ni autorizacion por sufijo. Autorizar pagina no autoriza
imagen, video, login, telemetria, carga de archivos ni credenciales.
Lo desconocido queda bloqueado y en auditoria. El propietario solo puede
aprobar las entradas del catalogo local; no agrega destinos remotos
automaticamente. El perfil conserva deny-all de inicio.

Candidatos de laboratorio: www.youtube.com (pagina), i.ytimg.com
(imagen; candidato, no dependencia medida), www.youtube-nocookie.com
(embed). [Ayuda oficial YouTube embed](https://support.google.com/youtube/answer/171780)
documenta el origen de privacidad mejorada. [Requisitos de YouTube](https://support.google.com/youtube/answer/78358)
describe el caudal recomendado, por ejemplo 5 Mbps para 1080p. Esto
no demuestra una lista completa de hosts para Brave.
Los CDN dinamicos desconocidos se registran para revision, no se
autorizan por pertenecer a googlevideo.com. El ejemplo de CDN es ficticio.
No hay permiso para descargar video ni enviar solicitudes reales.

## Fronteras

- Rust safe no_std, cero heap en el registro. Maximo 16 destinos y 16
  eventos de auditoria; al rotar se cuenta lo perdido.
- Host DNS canonico ASCII, labels y longitud cerrados. Se rechazan URL,
  wildcard, userinfo, IP literal, mayusculas, sufijo falso y encoding.
- La auditoria solo muestra metadatos locales, host canonico, perfil,
  motivo, secuencia y epoca. Entradas invalidas o actores no confiables
  no dejan texto de host, ruta, query, payload ni secreto.
- Actor Browser y clase de dato los debe proporcionar un receptor local
  autenticado, no una cabecera web. El fixture no acredita autenticacion
  IPC ni inspeccion de contenido cifrado.
- AwaitRelay es permiso pendiente, no salida. requested_policy entrega
  tabla solicitada a RustBridge y techo independiente; RouteGuard,
  proxy remoto y TLS siguen necesarios. Revocar cambia la epoca y exige
  invalidar las concesiones del puente/transportes; las pruebas hacen
  esa invalidacion explicita. No se promete ocultar la IP ni navegar.
- La consola HOST es aparte del terminal nativo BMO, que sigue mostrando
  estado de su perfil YouTube exacto; la integracion IPC requiere otro paso.

## Reproducir

```powershell
cargo test --manifest-path REDZ/profiles/Cargo.toml --locked --offline
cargo clippy --manifest-path REDZ/profiles/Cargo.toml --locked --offline --all-targets -- -D warnings
cargo build --manifest-path REDZ/profiles/Cargo.toml --locked --offline --lib --target x86_64-unknown-none --release
cargo run --manifest-path REDZ/profiles/Cargo.toml --locked --offline
python -B -m tools.network.red_profiles_guest --review
```

Comandos HOST (todas las solicitudes son simuladas): listar, permitir
HOST, bloquear HOST, simular HOST pagina/imagen/video/api, auditoria,
revocar, salir. Sin sockets, sin escritura de permisos persistentes.
Pruebas: seis grupos HOST, tres arranques CPL3 (propietario repetido y
negativos). Ver Reports/redz-profiles-host.json y redz-profiles-guest.json.

Siguiente: perfil autenticado residente en Ring 3 y terminal mediante
IPC real, luego navegador en red cerrada; TLS, resolver, CDN real y rutas
remotas sujetas al consentimiento y limites. CORE integrado sin cambios.
