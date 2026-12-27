# REDZ consola / catalogo de sitio exacto

Estado: CLI HOST offline y adaptador de campo de escritura en QEMU
CPL3. BMO dispone de entrada de texto, pero aun no de terminal general
interactivo con IPC vivo de autoridad. No confundir este CLI con
una instalacion del shell en METAL ni con la consola Windows del
usuario. No abre sockets ni modifica politicas persistentes.

## Comandos del propietario

    redz ver youtube
    redz estado youtube
    redz permitir youtube
    redz bloquear youtube

El unico alias de este catalogo es youtube, exactamente en minusculas.
Ficha inmutable: https://www.youtube.com:443. El sitio usa TLS sobre
TCP 443; no se concede youtube.com sin www, IP, otros puertos, HTTP,
sufijos, prefijos, comodines, usuario@host, caracteres Unicode ni
otros dominios. El alias no se resuelve mediante DNS o texto libre.
CDN, medios, API y otros origenes deben incorporarse por entrada
especifica y autorizada, no heredar el permiso del sitio principal.
DNS no acredita identidad del sitio; TLS valido para el nombre exacto,
cadena y tiempo son necesarios. La comprobacion de PKI corresponde
al verificador TLS real, no a un texto recibido desde Internet.

## Transiciones

- BLOQUEADO por defecto. Solo un comando local autenticado del
  propietario puede permitir/bloquear. Red, otro principal, guardian
  de ruta y verificador TLS no pueden conceder esa autorizacion.
- PERMITIR concede un deseo local de conexion al sitio, no derecho
  global de salida. Estado PENDIENTE RELAY REMOTO. Repetirlo no
  incrementa epoca, no recompra cuota ni reemplaza rutas.
- El guardian de ruta, distinto del propietario, debe atestar
  RemoteOnly, peer, endpoint y epoca del mismo catalogo. Relay HOST
  local como el del experimento YouTube anterior resulta denegado.
  El comando no cambia a salida directa ni configura una VPN.
- Una ruta autorizada permite solo el handshake TLS. Verificador
  independiente confirma el nombre exacto y cadena/tiempo validos
  para el lease de esa epoca. Certificado no valido revoca la
  sesion y no permite reintentar aseveraciones para el mismo lease.
  Solo entonces pasa la comprobacion de aplicacion al mismo origen;
  continua aplicando la ruta y la capa de cuotas/objetos REDZ.
- BLOQUEAR retira ruta y lease, incrementa epoca. Perdida de relay,
  ruta ajena o fallo de TLS no permite fallback. En produccion estos
  vetos deben iniciar parada, drenaje y revocacion del transporte
  real; el modelo local no corta hardware ni redes del HOST.

El modelo recibe IDs y resultados de TLS suministrados por autoridades
confiables de laboratorio. No son credenciales de IPC reales, no son
validacion criptografica de un certificado externo y no constituyen
prueba de ocultacion IP. El guardian BMO debe autenticar el origen
del mensaje y las capacidades antes de integrar esta consola con
la sesion de red. No permitir a una aplicacion etiquetarse Owner.

## Evidencia

- 23 pruebas Rust HOST, Clippy limpio y prueba real del CLI offline.
  Incluye mutaciones de cada byte del hostname, sufijos y alias falsos,
  caracteres no ASCII, comandos inyectados, actores ajenos, origen
  incorrecto, TLS sin verificar, certificado falso simulado, epoca
  caducada, relay local y perdida de ruta.
- [Seis arranques CPL3](../../Reports/redz-console-guest.json):
  cliente recibe caracteres via el Field de texto existente y procesa
  las celdas declaradas; estado positivo/repetido, alias ajeno, relay
  local, handshake y revocacion, certificado falso simulado.
  Sin NIC, no se instala en CORE, mismo supervisor de laboratorio.
- La [prueba de Brave RemoteOnly anterior](../../Reports/redz-routes-brave.json)
  sigue valida: CONNECT 403 sin conectarse a YouTube cuando no hay
  intermediario remoto. Este comando no la desactiva automaticamente.

## Uso local sin sockets

    cargo run --manifest-path REDZ/console/Cargo.toml --locked --offline --bin redz

    REDZ> redz estado youtube
    REDZ youtube | https://www.youtube.com:443 | BLOQUEADO | epoca 1
    REDZ> redz permitir youtube
    REDZ youtube | https://www.youtube.com:443 | PERMISO LOCAL / PENDIENTE RELAY REMOTO | epoca 2
    REDZ> redz permitir youtube.com.evil
    DENEGADO: Site
    REDZ> redz bloquear youtube
    REDZ youtube | https://www.youtube.com:443 | BLOQUEADO | epoca 3
    REDZ> salir

    cargo test --manifest-path REDZ/console/Cargo.toml --locked --offline
    cargo clippy --manifest-path REDZ/console/Cargo.toml --locked --offline --all-targets -- -D warnings
    python -B -m tools red_console_guest
    python -B -m tools red_console_guest --review

Siguiente: conectar el Field/terminal a autoridad IPC de propietario
verificada, persistencia con recibo y revocacion, verificador TLS y
relay remoto reales. No permisos por defecto ni acceso directo a Internet.
