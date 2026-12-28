# Audio del Ryzen: inventario previo

Inventario de Windows de solo lectura, 19 de diciembre de 2026 (UTC-05).
No verifica los grupos AMD-Vi, DMA, IRQ ni un driver de BMO.

| Funcion | BDF | ID | Observacion |
|---|---|---|---|
| AMD High Definition Audio | 2b:00.4 | 1022:1487 | Codec Realtek 10ec:0897 |
| AMD xHCI | 2b:00.3 | 1022:149c | Transporte del audio USB conectado |
| NVIDIA High Definition Audio | 29:00.1 | 10de:228e | Codec NVIDIA 10de:009f |

La salida predeterminada de Windows, tanto para reproduccion normal
como para comunicaciones, es Altavoces (2- USB Audio Device), USB
1b3f:2008. Se verifico el destino WinRT y el encadenamiento de padres
PnP, sin guardar identificadores de instancia. El microfono usa el
mismo dispositivo USB. HDA y xHCI de AMD comparten slot PCI; eso no
determina si pueden recibir dominios independientes.

Para la salida habitual priorizar USB Audio Class sobre el xHCI AMD,
despues de confirmar interfaces, transferencias isocronas y aislamiento
del grupo completo. Para analogico integrado, tratar el HDA AMD con
Realtek como otra ruta. No instalar AC97 de QEMU en la placa.
