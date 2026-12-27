# RED MAESTRO: mapa de trabajo

Estado HOST parcial. Codec HTTP y puente REDZ comprobados en HOST;
no abre conexiones ni ejecuta una pila de red.
Contrato principal: [RED MAESTRO](../../Doc/Ring3/RED-MAESTRO.md).

| Ruta propuesta (aun no creada) | Dueno |
|---|---|
| contract/ | Esquema tipado, limites, identidad y recibos |
| link/ | Adaptadores NIC y Ethernet/IP |
| [transport/](transport/README.md) | Ethernet/TCP Rust en memoria y NIC inventariada en QEMU; driver pendiente |
| crypto/ | Adaptador TLS y custodia de claves |
| [http/](http/README.md) | Codec HTTP/1.1, framing HTTP/2/3 y adaptador REDZ (HOST) |
| policy/ | Admision y derechos especificos |
| bridge/ | IPC local, traduccion tipada sin autoridad remota |
| master/ | Colas, creditos y reparto de flujo |
| guardian/ | Observacion, revocacion y recuperacion |
| tests/ | Vectores sinteticos y pruebas de contrato HOST |

HTTP es miembro de ring3/Cargo.toml. Continuar por RED-0/1 con contratos
y parser puro; no inventar permisos de red, numeros de INVOKE ni acceso
al hardware. Los demas nombres son rutas propuestas, no servicios.

## Banco VirtIO siguiente
[Contrato VirtIO moderno](virtio/README.md): modelo PCI/features/colas
Rust independiente en CPL3 con snapshot Q35 observado. No programa
MMIO/DMA ni habilita NIC; no modifica la prueba TCP anterior. Requiere
perfil IOMMU exclusivo y concesiones reales antes del siguiente paso.
