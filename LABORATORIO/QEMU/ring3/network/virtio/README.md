# VirtIO-net / RED MAESTRO 0.1.0

Estado: **modelo de driver HOST y QEMU CPL3**, no driver activo. Rust
no_std, forbid unsafe, cero dependencias. La ruta anterior de HTTP,
REDZ y smoltcp permanece intacta. CORE/EFI/metal: cero modificaciones.

Referencia: [VirtIO 1.3](https://docs.oasis-open.org/virtio/virtio/v1.3/virtio-v1.3.html),
secciones 2.7, 3.1, 4.1.4 y 5.1. Perfil deliberadamente pequeno:
VirtIO-net moderno PCI 1AF4:1041, una cola RX y una TX, split ring,
sin offloads, indirectos, multiqueue, packed ring ni notification data.

## Fronteras

- pci: analiza copia de 256 B del config PCI, no acceso MMIO directo.
  Cadena limitada, identidad, BAR de memoria, mitad alta, duplicados,
  solapamientos, notificacion con multiplicador y acceso de 16 bits.
  Tamano BAR suministrado por inventario confiable; no es una concesion.
- negotiation: maquina de estados sombra. Seleccion exacta VERSION_1,
  ACCESS_PLATFORM y MAC; sin permiso exclusivo pasa a Failed. El
  booleano del laboratorio no es una credencial BMO ni confirma que
  el dispositivo haya aceptado features; no escribe status real.
- queue: 8 por sentido, buffer fijo de 2048 B, descriptor de 16 B.
  RX admite 12 B de header + 14..1514 B de Ethernet; TX espera used.len
  cero. Sin cadenas ni reuso de un descriptor pendiente. Fallo de
  propietario, longitud, indice o epoca cierra nuevas concesiones.
  El campo used.id real no incluye epoca: solo un drenaje y reset
  hardware verificados permiten reutilizar una cola entre epocas.
  Tampoco se puede detectar un id duplicado que coincida con un nuevo
  envio despues del reuso: no prometer inmunidad de un dispositivo
  malicioso. La propiedad de datos y el IOMMU deben limitar el dano.

Plan de arena de 14 paginas (56 KiB, 57344 B): seis paginas independientes
para las tablas de descriptor/available/used RX y TX; cuatro paginas
para cada grupo de buffers. Esto permite aplicar derechos DMA distintos
por pagina: lectura para descriptor/available/TX y escritura para used/RX
segun capacidades de IOMMU. No es un mapeo real. No se considera drenado
un dominio fisico porque la cola sombra haya quedado vacia.

## Evidencia

- 29 pruebas HOST, Clippy sin avisos, build x86_64-unknown-none.
  Incluye 2048 mutaciones de un bit, 4096 mutaciones deterministas
  multiples, 65537 transferencias sombra para probar wrap de 16 bits.
- [Snapshot Q35](fixtures/q35.bin), capturado por QMP de la NIC
  00:06.0 (ECAM observado, 256 bytes). BAR4: common 0, ISR 0x1000,
  device 0x2000, notify 0x3000, multiplicador 4. BAR1 MSI-X. BAR6 es
  ROM, fuera del perfil. No se programa PCI ni DMA.
- El firmware virtual dejo PCI_COMMAND=0x0007 (BME ya activo).
  No confundir "sin concesiones nuevas" con BME apagado. El hub solo
  tiene un puerto y QEMU avisa que no esta conectado a HOST.
  Perfil previo sin AMD-Vi: NO apto para habilitar colas.
- [Recibo QEMU](../../../Reports/red-virtio-guest.json): captura inicial
  sobre imagen TCP previa cotejada; cinco arranques Rust CPL3 separados
  con snapshot igual al dispositivo virtual de cada arranque. Modelo
  positivo y repetido, cadena circular, dominio denegado, longitud
  excesiva. CS 0x23, PTE verificadas, supervisor previo 791 B.
  El invitado analiza copia constante de PCI, no toca la NIC.
  Trafico de NIC: no probado; DMA: no concedido.

## Reproducir

    cargo test --manifest-path ring3/network/virtio/Cargo.toml --locked --offline
    cargo clippy --manifest-path ring3/network/virtio/Cargo.toml --locked --offline --all-targets -- -D warnings
    python -B -m tools red_virtio_guest
    python -B -m tools red_virtio_guest --review

## Siguiente escalon: driver real

1. Perfil Q35 exclusivo, AMD-Vi, iommu_platform=on y dispositivo
   inventariado. Verificar BME efectivo apagado, DTE/IRT denegadas,
   RID y propiedad; no heredar autorizacion del perfil xHCI.
2. Probar concesion de las 14 paginas y MMIO por contrato verificable;
   verificar DTE, invalidacion y caso negativo de acceso fuera de
   arena. Ninguna escritura a NIC si falla la frontera. Documentar el
   presupuesto de supervisor separado antes de usarlo.
3. Reset, ACKNOWLEDGE, DRIVER, features, FEATURES_OK readback, dos
   colas vacias, DRIVER_OK, notificacion y used ring reales.
   Probar tramas RX/TX en red cerrada, y reset/drenaje/revocacion.
4. Integrar smoltcp y REDZ; HTTP 200 desde invitado con Brave HOST
   sobre loopback; egress denegado, carga concurrente limitada,
   paquetes truncados, perdida y recuperacion. Captura del navegador
   real y recibo del trayecto, no proxy que invente respuesta.
5. Cliente web externo: DNS, rutas, TCP/TLS, certificado/hostname,
   negociacion HTTP/2 y HTTP/3 (HPACK/QPACK/QUIC), cuotas y aislamiento
   del navegador. Youtube requiere todo eso y medios; no se promete
   compatibilidad antes de probarlo. Brave en HOST accediendo a BMO
   no equivale a Brave ejecutandose dentro de BMO.

## Avance posterior: tarjeta activa
El [banco vivo Q35](LIVE.md) si transmite y recibe ARP por VirtIO real
con AMD-Vi. Se mantiene separado de este contrato sombra. No es
Internet, no es Brave dentro de BMO, no es una instalacion METAL.
