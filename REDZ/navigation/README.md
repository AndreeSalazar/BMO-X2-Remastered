# REDZ Navegacion temporal 0.1.0 / suite 0.5.1

Motivo: una visita no debe heredar permiso permanente al PC ni a una
pestana nueva. Estado HOST y QEMU CPL3 aislado; sin red real, sin metal.

## Vida de una visita

1. El propietario elige entrar a un perfil local exacto. Solo los
   origenes registrados en ese perfil se solicitan automaticamente.
2. El techo independiente debe aceptar TODAS las reglas; un fallo
   revoca todo antes de publicar la visita. Default deny, sin wildcard.
3. La visita se identifica por serial, epoca, perfil y plazo. Ninguna
   actividad de navegador prolonga el plazo. Limitado por contrato
   inicial a 1..60000 ms; el usuario puede cerrar antes.
4. Cerrar pestana, cambio de perfil, revocacion, vencimiento o reloj
   regresivo retiran los permisos y el puente logico. Al regresar
   se crea una visita nueva; una pestana antigua no puede usarla.
5. El registro conserva solo auditoria acotada; no persiste permisos
   ni lee cookies, historial o credenciales. No borra archivos del
   usuario. Limpieza de contenedor temporal de browser, buffers reales,
   sockets y drenaje IPC requieren su propio contrato del servicio.

Las etiquetas Owner y Browser son del fixture; el receptor IPC real
debe autenticarlas. AwaitRelay significa pendiente y no permite dial.
El perfil ejemplo del laboratorio solicita www.youtube.com y i.ytimg.com
exactos; otros origenes quedan denegados. No es un mapa completo de YouTube.
El reloj de QEMU es sintetico; en HOST la consola espera mediante
recv_timeout y clock monotono, sin bucle ocupado ni requerir tecla.

## Comandos HOST de demostracion

```powershell
cargo run --manifest-path REDZ/navigation/Cargo.toml --locked --offline
```

redz entrar youtube [ms], redz entrar ejemplo [ms], redz estado,
redz simular HOST pagina/imagen, redz cerrar, redz cerrar-pestana, salir.
Estas operaciones son locales, sin navegador ni conexion real.
La consola nativa BMO todavia no enlaza este servicio.

## Pruebas

```powershell
cargo test --manifest-path REDZ/navigation/Cargo.toml --locked --offline
cargo clippy --manifest-path REDZ/navigation/Cargo.toml --locked --offline --all-targets -- -D warnings
cargo build --manifest-path REDZ/navigation/Cargo.toml --locked --offline --lib --target x86_64-unknown-none --release
python -B -m tools.network.red_navigation_host
python -B -m tools.network.red_navigation_guest --review
```

Seis grupos HOST, incluida expiracion sin extender por actividad,
reentrada, cambio de perfil, cierre de pestana, techo independiente
y reloj invalido. La consola HOST paso una expiracion real de 100 ms
sin teclado. Tres arranques CPL3 con plazo sintetico y cierre.
Reports/redz-navigation-host.json y redz-navigation-guest.json.
Siguiente integrar observaciones del temporizador y pestana a IPC
autentico y drenar sockets/recursos de browser; no se ha habilitado
red externa ni modificado CORE.
