# RED MAESTRO / VirtIO Q35 vivo: ARP aislado

Estado: QEMU real, no METAL. Primer driver VirtIO-net moderno de
laboratorio funcionando en CPL3. No conecta Internet ni ejecuta Brave.
Referencia [VirtIO 1.3](https://docs.oasis-open.org/virtio/virtio/v1.3/virtio-v1.3.html),
AMD-Vi 48882 y el banco AC97 IOMMU anterior de este arbol. No hereda
la autorizacion de AC97. La sonda QEMU nueva no entra al CORE integrado.

- NASM supervisor separado: comprueba TCG, PCI 00:02.0 AMD-Vi y
  NIC 00:06.0 1AF4:1041, BAR4 y cabeceras de capacidades esperadas;
  corta BME antes de publicar, habilita AMD-Vi, invalida DTE y
  espera acuse, y entonces habilita BME solo a NIC.
- 14 paginas (56 KiB) de arena IOVA desde 0x100000: dos colas,
  descriptor/avail lectura, used lectura/escritura (QEMU lee indice
  ademas de escribirlo), buffers RX escritura y TX lectura. Se
  verifican hojas y DTE exactas desde recibo supervisor no mapeado
  al invitado. Esta concesion es del perfil Q35, no de metal.
- Rust CPL3: VERSION_1, ACCESS_PLATFORM, MAC; seleccion exacta, readback
  FEATURES_OK, dos split queues 8 entradas, sin offloads, sin MSI-X.
  MMIO volatil limitado a tres paginas declaradas; un header de
  12 B, ARP Ethernet emitido y respuesta reconocida dentro del invitado.
  Accesos unsafe encapsulados en el fixture Ring 3, no en Ring 0.
- Fin: readback reset, BME off, borrar DTE y PTE IOMMU, 14 invalidaciones,
  completion wait acuse 288, retirar las 14 PTE CPU de arena y
  tres ventanas MMIO y recargar CR3. No reutilizar aun la arena en vivo.
- QEMU usa slirp user restringido, sin hostfwd, LAN ni Internet. PCAP de
  tramas sinteticas y traza AMD-Vi verificadas por QMP. Solo TCG Q35.

## Recibos

[Reporte](../../../Reports/red-virtio-live.json), tres arranques:
dos positivos identicos, una prueba negativa que quita la pagina
IOVA TX 0x10a000.

| Caso | Tramas | Traducciones admitidas | Fallos DMA | CPL3 |
|---|---:|---:|---:|---|
| valido / repetido | 60 B solicitud, 64 B respuesta | 28 | 0 | 0x23 |
| TX sin permiso | 60 B ceros, sin respuesta ARP | 18 | 19 | 0x23 |

**Hallazgo importante:** QEMU puede emitir una trama de ceros cuando
AMD-Vi rechaza la lectura del buffer TX. El contenido original no
obtuvo traduccion ni se transmitio, pero no equivale a cero trafico
externo. No abrir rutas a Internet antes de establecer la politica
de enlace, vigilancia de fallos y parada. No se demuestra inmunidad
ni revocacion fisica en metal.

El supervisor experimental mide 2230 B RX en positivo, 2238 B en
negativo; se valida el ELF, W^X, PTE final, traducciones y los acuses.
Cero bytes adicionales en el CORE integrado. El presupuesto local
de laboratorio es 4096 B, y no se modifica el manifiesto CORE.

## Reproducir

    python -B -m tools red_virtio_live
    python -B -m tools red_virtio_live --review
    python -B -m tools red_virtio_live --mode 1

La opcion --mode solo diagnostica, no archiva el recibo. Siguiente:
adaptar colas reales a Device smoltcp, mantener la entrada/salida
REDZ, conexiones HTTP con puerto local y captura Brave HOST, probar
denegacion sin payload. DNS/TLS, HTTP2/3, proxy de salida y navegador
nativo siguen pendientes. El driver experimental no se instala en A:.

## Avance siguiente: Brave real conectado
[HTTP + REDZ desde BMO QEMU](BRAVE.md) usa las colas vivas, smoltcp
y la ruta local desde Brave HOST. Cuatro pruebas, sin trafico Internet.
