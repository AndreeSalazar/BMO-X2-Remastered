# REDZ / Tunel HTTPS de destino unico

Estado: QEMU real con VirtIO y AMD-Vi; HTTPS externo a YouTube mediante
relay fijo del HOST, NO DNS nativo BMO, NO Internet general, NO
navegador nativo, NO reproduccion de video. Browser headless Brave usa
perfil temporal, sin cuenta, cookies personales, portapapeles ni
almacen del usuario. El cliente TLS HOST conserva validacion de
certificados y hostname; BMO reenvia TLS opaco y no lo descifra.
No modificar el almacen de certificados del usuario.

Referencia [RFC 9110 9.3.6](https://www.rfc-editor.org/rfc/rfc9110.html)
y [configuracion user/guestfwd de QEMU](https://www.qemu.org/docs/master/system/invocation.html).
El tunel no cambia las reglas del servidor HTTP origen anterior.

## Autoridades y limites

- CONNECT de HTTP/1.1 estrictamente www.youtube.com:443; Host igual
  y unico; limite 4096 B de cabecera, 8 campos, CRLF, sin cuerpo,
  transferencia, credencial de proxy ni otros destinos. Token Rust
  Permit construido solo al acabar el analisis; no es credencial
  BMO ni puede ser otorgado por datos externos.
- REDZ: dos sesiones, un destino local de laboratorio fijo, 1 MiB
  entrada TLS, 256 KiB salida TLS y 60 s. Al denegar cualquier sesion
  no se abre conexion de salida; al exceder cuota cierra. No refund.
  El reloj RDTSC TCG sigue siendo aproximado, no reloj confiable de
  produccion. El anfitrion tiene limite independiente.
- QEMU restrict=on con dos rutas explicitas: HOST 127.0.0.1:8080
  hacia invitado y guestfwd 10.0.2.100:443 a relay HOST loopback.
  No hay ruta por defecto en BMO, ni TAP/LAN, ni DNS dentro del
  invitado. Relay HOST resuelve exclusivamente www.youtube.com,
  comprueba IPv4 publica y conecta exclusivamente puerto 443. No
  genera respuestas HTTPS ni termina TLS. Comprueba primer registro
  TLS y aplica techos independientes.
- Brave intenta dominios de fondo aun con opciones headless. En una
  prueba exploratoria, intento static.ads.brave.com:443 primero y el
  invitado cerro ese CONNECT. Para la captura final, prefiltro HOST
  loopback rechaza toda solicitud salvo el unico CONNECT de YouTube
  que reenvia intacto al invitado. El prefiltro nunca genera 200 ni
  conecta Internet. Una prueba PAC no fue aceptada como evidencia:
  no habia recibo de transito de invitado.
- JavaScript desactivado, solo URL exacta permitida en browser.
  La portada devuelve HTML pero queda en esqueleto porque faltan
  recursos. No se permite ejecutar anuncios, descargar videos ni
  otras paginas. La captura robots.txt muestra contenido real.
- El endpoint publico TLS autentica con Windows/Brave, no BMO. El
  relay solo verifica destino/IP y cuotas, no identidad semantica de
  todo trafico cifrado. No prueba que todas las aplicaciones sean
  seguras ni que no se pueda exfiltrar contenido dentro de un flujo
  TLS expresamente autorizado.

## Evidencia

- 11 pruebas HOST, Clippy limpio, build x86_64-unknown-none.
- [Cinco casos reales](../../../Reports/red-youtube-tunnel.json):
  TLS 1.3 local con CA temporal de prueba no instalada; denegacion
  inicial cero bytes; TLS 1.3 certificado publico validado a
  /robots.txt; Brave HTTPS portada; Brave HTTPS robots.txt.
- [Portada](../../../Reports/red-youtube-home.png) HTML parcial real,
  HTTP 200, titulo YouTube; [robots](../../../Reports/red-youtube-robots.png)
  HTTP 200, contenido visible. En el recibo final portada: 103528 B
  TLS recibidos, 2680 B enviados; robots Brave: 8173/2753. Se cotejan
  los dos flujos TCP capturados de la NIC, cifrado exactamente igual
  antes/despues del invitado, contadores REDZ y contadores del relay.
  No se archiva cuerpo externo descifrado. Hash de captura y datos
  de trafico en recibo. El estado de cierre QEMU advierte WSAEventSelect
  y puede informar reset remoto tras el cierre del navegador; no se
  oculta el aviso. BME off, DTE/PTE retiradas, CS 0x23.
- [Pruebas de privacidad](../../../Reports/red-privacy-guest.json):
  dos accesos negativos desde cliente CPL3 a una pagina supervisor
  sintetica y pagina ajena no mapeada. #PF 5 y #PF 4, respectivamente;
  0 bytes leidos, 0 tramas, BME off y revocacion de DMA/MMIO. No se
  intentan leer archivos reales del usuario ni se prueba aun un
  filesystem de BMO con procesos concurrentes.
- CORE, EFI, A:, perfiles metal y prueba SONDA20 intactos.

## Contrato futuro PC Soberano: datos privados

1. El proceso driver solo recibe MMIO, arena DMA y buffers de IPC
   necesarios. Sin handles de archivos, credenciales, portapapeles,
   perfiles de navegador, teclado o pantalla. Guardian de memoria
   y archivos son autoridades distintas.
2. Una solicitud de aplicacion tiene identidad y procedencia verificadas
   por BMO; el lenguaje REDZ decide destino, direccion, puerto, cuota,
   duracion y clase. Las etiquetas de procedencia no se aceptan
   de la red ni de una aplicacion no confiable.
3. Perfil receptivo: separar salida de control (solicitud minima,
   handshake, ACK) de payload de aplicacion. Cero salida absoluta
   significa no TCP/TLS ni web interactiva. Bloquear por defecto
   lectura de datos privados, subida y telemetria; permitir dato
   explicito solo con autorizacion del propietario.
4. La capa TLS es opaca para REDZ. No fingir inspeccion de contrasenas
   cifradas ni instalar certificados de interceptacion. Para impedir
   salida de datos sensibles dentro de una sesion admitida hace falta
   cooperacion de endpoint, separacion de datos y capacidades,
   no solo una cuota de bytes. Autorizar solo un buffer/publicacion
   concreto, nunca un directorio o toda la memoria.
5. Perfil real de red: reloj BMO monotono, IPC autenticado, guardian
   DMA por RID y evento de fallo con cierre; DNS y TLS nativos propios
   o bibliotecas verificadas, concurrencia limitada y drenaje.
   Solo entonces ampliar dominios de YouTube uno por uno (CDN, JS,
   medios) con catalogo local y prueba negativa. No abrir comodines.

## Reproducir

    cargo test --manifest-path ring3/network/tunnel/Cargo.toml --locked --offline
    cargo clippy --manifest-path ring3/network/tunnel/Cargo.toml --locked --offline --all-targets -- -D warnings
    python -B -m tools red_youtube_tunnel
    python -B -m tools red_youtube_tunnel --deny
    python -B -m tools red_youtube_review
    python -B -m tools red_privacy_guest --review

Con autorizacion explicita para conexion publica: red_youtube_tunnel
--external, --external --browser, --external --browser --homepage.
El recibo se guarda en build/host por ejecucion, sin reemplazar
evidencia. No incluir las claves de laboratorio en el repositorio;
eliminar al terminar. El informe consolidado conserva huellas y
metadatos, no el contenido cifrado capturado ni datos personales.

## Capas de veto independientes
[REDZ Cebolla](../../../REDZ/layers/README.md): seis limites que solo
reducen el permiso inicial, con banco de objetos de un solo uso. Modelo
HOST/QEMU separado; no esta instalado en este tunel todavia.
