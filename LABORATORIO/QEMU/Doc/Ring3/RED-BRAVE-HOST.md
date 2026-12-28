# Brave real / banco HOST de HTTP y REDZ

Se ejecuta **Brave instalado en Windows** con perfil temporal sin
ventana, usando Playwright solo como conductor de la prueba.
El servidor es el [ejemplo Rust](../../ring3/network/transport/examples/host_brave.rs)
que escucha exclusivamente 127.0.0.1:8080; el navegador resuelve
bmo.test a 127.0.0.1 en su contexto aislado. Se interceptan otras
solicitudes del contexto y se abortan. No se abre LAN/Internet,
no se modifica el perfil habitual de Brave ni se mantiene un proceso
servidor al terminar.

El ejemplo usa exactamente LocalServer de Rust + REDZ + codec HTTP:
contexto de laboratorio, dos sesiones y un presupuesto de salida
independiente. El socket TCP pertenece a Windows, **no** a smoltcp
del invitado BMO ni a la NIC QEMU. El banco no usa un proxy hacia BMO.
Es una comprobacion separada de interoperabilidad HTTP de navegador.

| Prueba | Brave | Rust + REDZ |
|---|---|---|
| Allow | HTTP 200, DOM muestra Rust + REDZ autorizado | 104 bytes publicadas |
| Deny egress | ERR_EMPTY_RESPONSE, sin pagina | Policy(Limit), 0 bytes publicadas |

[Captura real de Brave](../../Reports/red-brave-host.png) y
[recibo](../../Reports/red-brave-host.json) con SHA. Vista textual
simple, sin interfaz inventada. No es un framebuffer de BMO QEMU.

## Reproducir

```powershell
cargo build --manifest-path ring3/network/transport/Cargo.toml --locked --offline --release --example host_brave
python -B -m tools red_brave_host
python -B -m tools red_brave_host --review
```

La prueba requiere el puerto libre y el navegador en Windows. Si el
puerto o el navegador no estan disponibles, detener; no matar otro
servidor ni reutilizar el perfil del usuario. Los archivos de captura
se reservan como evidencia; la orden normal no los sobreescribe.
La ruta real Brave -> dispositivo VirtIO -> TCP Rust en BMO QEMU
sigue pendiente del driver, aislamiento DMA/IRQ y red virtual cerrada.
