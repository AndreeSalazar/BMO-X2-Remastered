# REDZ / Ruta de privacidad obligatoria

Estado: modelo Rust HOST y banco real Q35 cerrado. NO VPN, NO Tor, NO
Steam Datagram Relay implementados por REDZ; NO servidor de juegos real,
NO cambio de IP publica, NO prueba de anonimato. No se modifica la
conexion de Windows ni se solicita un proveedor.

Un servidor remoto de juego puede observar la direccion fuente de una
conexion directa. Para ocultarla al destino hace falta egress remoto
independiente (VPN o relay de juego autorizado); el intermediario si
puede conocer la direccion del cliente. Un relay local como el de la
prueba YouTube anterior no oculta la IP publica de salida. UDP es
importante para juegos; TCP encapsulado en el laboratorio no equivale
a transportar Left 4 Dead 2 ni a medir su latencia.

Referencias [Steam Datagram Relay](https://partner.steamgames.com/doc/features/multiplayer/steamdatagramrelay),
[WireGuard cryptokey routing](https://www.wireguard.com/) y
[QEMU restrict / guestfwd](https://www.qemu.org/docs/master/system/invocation.html).
SDR puede proteger IP cuando el juego realmente lo usa, pero el SDK
puede optar por UDP directo. No asumir que cada partida de Left 4 Dead 2
usa SDR; cualquier salida directa debe ser bloqueada antes de enviar.

## Contrato

Se aplica como veto adicional a [REDZ cebolla](../layers/README.md),
no sustituye sus cuotas ni el guardian de memoria. La politica inicial
de propietario debe permitir la tupla exacta y clase previamente.
Ruta logica (destino de juego) y endpoint externo del intermediario son
dos autoridades distintas. El modelo liga scope, ID, epoca, endpoint,
identidad y soporte del protocolo interior; nunca entrega al transporte
la direccion del destino directo. El unico callback dial recibe el
endpoint previamente aprobado. Un ticket permite un dial, y cada
publicacion requiere observar la misma ruta y su salud. Sin health,
expiracion o fallo de dial deja el perfil Blocked. No hay reconexion
automatica directa ni infinita: maximo tres intentos dentro del plazo,
y fallo real exige nueva decision de guardian/propietario.

RemoteOnly rechaza relay local, lab, identidad no verificada, egress
remoto no verificado, endpoint obviamente local, rutas/epocas
distintas y capacidades UDP/TCP no presentes. Denegacion de otras
tuplas incluye puertos DNS, STUN y juego distinto. Las comprobaciones
numericas de IP son conservadoras y no son prueba de propiedad o de
alcance publico; una atestacion booleana es una abstraccion de
laboratorio que debera venir de un guardian autenticado. Un proveedor
remoto puede recopilar metadatos; hay que elegir y auditarlo.
El reloj real, enforcement de NIC y kill switch fuera del mismo
proceso siguen siendo necesarias. No afirmar "sin fugas" por un modelo.

## Pruebas

23 pruebas HOST Rust; Clippy limpio. [Banco vivo](../../Reports/redz-routes-live.json),
tres arranques Q35 con AMD-Vi y NIC real, exclusivamente slirp
restrict=on:

- Relay sint?tico: invitado recibe 4 bytes de ACK de HOST loopback
  8443 mediante la unica regla guestfwd 10.0.2.100:443. Al declarar
  perdida, la politica bloquea nuevas llamadas. Todo TCP de salida
  observado se dirige a ese endpoint virtual, 4 B de payload.
- Relay ausente: no endpoint configurado, ninguna salida TCP ni
  payload; no fallback.
- Bypass: cliente de prueba deliberadamente omite el gate e intenta
  conectar 10.0.2.2:8444, un canario local HOST en 127.0.0.1. Se
  observa SYN de intento en NIC virtual, pero no acepta conexion el
  canario y no sale payload. No confundir esto con cero tramas
  virtuales: la segunda frontera restrict bloqueo la conexion.
- En cada prueba revoca BME, DTE, PTE IOMMU y aliases de usuario;
  CS 0x23. No se habilita red fisica, no se conoce ni transmite la
  IP publica del usuario. Caso positivo no es prueba de VPN/SDR.

## Brave con perfil RemoteOnly (negativo real)

[Recibo](../../Reports/redz-routes-brave.json) y
[captura](../../Reports/redz-routes-brave.png): Brave headless real
pide https://www.youtube.com, una pasarela HOST local filtra fondo
y pasa CONNECT intacto al BMO invitado. No hay guestfwd, relay externo,
ni ruta por defecto. El invitado reconoce el CONNECT, verifica que el
relay local no satisface RemoteOnly y devuelve HTTP 403 Forbidden.
Brave muestra ERR_TUNNEL_CONNECTION_FAILED. El PCAP solo tiene el
dialogo TCP loopback de laboratorio y la respuesta 403; no conexion
a YouTube, ni fallback por HOST, ni datos del usuario. Se revoca DMA.

Para reabrir hay que seleccionar y verificar un intermediario remoto
real de confianza y configurar guardia de salida IPv4/IPv6, UDP y
DNS; medir latencia y fugas con un endpoint consentido. No reutilizar
el relay HOST local anterior en RemoteOnly. TCP/HTTPS por relay es
diferente de UDP de juegos; la siguiente prueba de juego requiere
transporte compatible y una sesion autorizada, no atacar servidores.

## Reproducir

    cargo test --manifest-path REDZ/routes/Cargo.toml --locked --offline
    cargo clippy --manifest-path REDZ/routes/Cargo.toml --locked --offline --all-targets -- -D warnings
    python -B -m tools red_routes_live
    python -B -m tools red_routes_live --review
    python -B -m tools red_routes_brave
    python -B -m tools red_routes_brave --review

Sin cambios a CORE integrado, EFI, A:, red de Windows, ni metal.

## Comando de sitio
[Consola REDZ exacta](../console/README.md): permiso local por alias
oficial sin levantar RemoteOnly. El comando no sustituye al relay
remoto ni a la validacion TLS independiente.
