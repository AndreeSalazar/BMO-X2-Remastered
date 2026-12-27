# Transporte RED MAESTRO / Rust + REDZ (HOST y QEMU)

Estado: TCP/IPv4 y Ethernet **en memoria** verificados en HOST y
ejecutados en CPL3 BMO QEMU. NIC VirtIO moderna inventariada por QMP en
ese banco, conectada solo a un hub virtual sin otros puertos. Todavia
no hay driver activo, transferencia por la NIC, DMA, IRQ ni servidor
alcanzable por Brave. Nada de esto cambia CORE, kernel fisico o EFI.

## Dependencia acotada

Para no improvisar TCP, se adapta [smoltcp 0.14.0](https://github.com/smoltcp-rs/smoltcp/releases)
como biblioteca reemplazable Rust no_std (0BSD), con
default-features=false, Ethernet, IPv4, TCP y tabla de rutas desactivada.
No se activa std/alloc, raw sockets, TAP, DHCP, DNS ni interfaz fisica
del HOST. El [Cargo.lock](Cargo.lock) fija 8 paquetes externos con hashes y
[recibo HOST](../../../Reports/red-tcp-host.json) enumera licencias y
procedencia de cada uno. No confundir codigo upstream con lenguaje REDZ
o codec HTTP propios; no se incorpora ninguna dependencia a Ring 0.
El crate mantiene workspace separado de los otros clientes BMO.

Referencias: [TCP RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html),
[IPv4 RFC 791](https://www.rfc-editor.org/info/rfc791/),
[ARP RFC 826](https://www.rfc-editor.org/info/rfc826/) y
[VirtIO 1.3 (CSD01)](https://docs.oasis-open.org/virtio/virtio/v1.3/virtio-v1.3.html).
VirtIO moderno requiere un driver que negocie caracteristicas,
configuracion y colas de acuerdo con la especificacion; QMP no sustituye
esa negociacion.

## Arquitectura

| Pieza | Contrato |
|---|---|
| [link.rs](src/link.rs) | Dos colas Ethernet fijas, 4 tramas de hasta 1514 B por sentido, contador y contrapresion; sin heap, disco, sockets ni DMA |
| smoltcp | ARP, IPv4, TCP y sus estados sobre la interfaz Device; sin salida externa |
| [service.rs](src/service.rs) | Admite sesiones REDZ separadas ingress y egress; cobra cada nuevo fragmento antes de copiar al ensamblador, busca delimitador incrementalmente |
| HTTP Rust | Analiza una sola peticion GET /, Host bmo.test:8080 y sin cuerpo; rechaza otras rutas y datos sobrantes |
| REDZ | Validacion de origen local, cuotas, plazos y revocacion; no deduce principal de una IP remota |
| [lab.rs](src/lab.rs) | Dos extremos sinteticos sobre 192.0.2.1/2, un solo servicio; reloj determinista y prueba de perdida, sin NIC |

El banco fija 4 KiB de entrada por solicitud, hasta 64 fragmentos y una
unica ruta local, puerto 8080 y zona lab. El servidor cobra la entrada
y la salida como sesiones distintas de REDZ. La respuesta se serializa
en scratch privado y solo se publica si el permiso egress admite los
bytes. Una peticion valida pero con egress denegado no produce HTTP. Una
identidad ajena no puede consumir el credito de otro flujo. Un fallo del
mismo flujo cierra su estado logico; no confundir con drenaje de hardware.
No se interpreta codigo ni datos de red como politicas.

Este es un perfil de prueba; el context/techo/reloj son asignaciones
locales fijas, no autenticacion de red. Para el driver real la frontera
de seguridad tiene que ser un servicio Ring 3 con IPC y autoridad
verificada por BMO. Los tipos de Rust no sustituyen esa separacion.

## Resultados HOST y QEMU

| Caso | Fragmentos entregados al servicio | ARP | TCP | Respuesta HTTP |
|---|---:|---:|---:|---:|
| normal | 6 | 2 | 12 | 104 B |
| perdida deliberada de payload | 5 | 2 | 8 | 104 B |
| credito egress insuficiente | 6 | 2 | 12 | 0 B |

8 pruebas HOST, Clippy limpio; compilacion x86_64-unknown-none. Las tres
pruebas TCP se ejecutan asimismo como Rust CPL3 en BMO QEMU, con una
repeticion exacta del positivo (4 arranques). [Evidencia QEMU](../../../Reports/red-tcp-guest.json):
CS=0x23, salida UD2 prevista, 39 PTE de usuario cotejadas y guardas
sin mapeo. Reutiliza el supervisor de laboratorio ya fijado de 791 B,
48 tablas, 64 KiB de pila. CORE integrado: cero bytes nuevos.
El reloj de la red es sintetico, las cifras no miden velocidad real.

NIC inventariada: PCI 00:06.0, vendor 1AF4, device 1041, BAR MMIO de
4096/16384/262144 bytes. QEMU aviso explicito de hub sin conexion a
red HOST. No se toca configuracion PCI del invitado, no se programan
virtqueues, ni se concede MMIO, DMA o IRQ al cliente. Verificar los BAR
no significa confirmar propiedad exclusiva o haber transmitido.
Los paquetes de arriba circulan por el link en memoria, no por VirtIO.

## Reproducir

```powershell
cargo test --manifest-path ring3/network/transport/Cargo.toml --locked --offline -- --nocapture
cargo clippy --manifest-path ring3/network/transport/Cargo.toml --locked --offline --all-targets -- -D warnings
python -B -m tools red_tcp_guest
python -B -m tools red_tcp_guest --review
```

Cargo fetch primero solo si falta la dependencia fijada; no activar
red externa al ejecutar las pruebas.

## Proxima pagina en Brave

[Prueba HOST de Brave](../../../Doc/Ring3/RED-BRAVE-HOST.md): ya se recibe
HTTP 200 desde el servicio Rust + REDZ sobre Windows localhost y se
comprueba rechazo egress de cero bytes. No es trafico VirtIO ni BMO QEMU.

1. Implementar driver VirtIO moderno de Ring 3: leer capacidades PCI,
   negociar features, validar BARs, notificaciones y colas acotadas.
2. Cotejar dominio IOMMU y direcciones DMA confinadas con control negativo,
   propiedad del grupo, IRQ, parada, drenaje, revocacion y epoca. No
   reutilizar buffers sin recibo ni saltar el cierre de la frontera.
3. Conectar End/Device a la NIC virtual en vez de las colas de memoria,
   probar tramas con un cliente de laboratorio en el otro extremo.
4. Solo entonces acceso HOST exclusivamente loopback y abrir Brave con
   aviso. Mostrar respuesta real desde el invitado, pagina sencilla
   BMO / RED MAESTRO, sin servidor intermediario que simule el resultado.

DNS, TLS e Internet real quedan pendientes. No instalar este perfil en
METAL; no cuenta como cierre de las versiones integradas de Ring 0.
