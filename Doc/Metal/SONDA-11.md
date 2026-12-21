# Sonda 11. Driver de entrada en Q35

El servicio USB de Ring 3 necesita una funcion exclusiva antes de activar
DMA y antes de volver a conceder MMIO de reset. Probar doce CPU presentes
y el driver Rust en el BSP. Rechazar hermanos, puentes y recibos caducos.
Sin excepcion de datos. Solo Q35, nunca instalar este ELF en placa.

## Alcance

La 11 conserva los binarios de driver y lector Rust de input_pair. En
QEMU Q35 los dos usan el BSP, con doce CPU en MADT y once AP en reposo.
El ensayo positivo usa un xHCI virtual en 00:05.0 y comprueba tambien
la reubicacion a 00:06.0. No se conecta hardware del anfitrion.

El inventario exige hipervisor, BSP con APIC 0, modelo virtual, funcion
cero, cabecera simple y ausencia de las otras siete funciones de la
ranura. Antes de permitir reset del driver se repiten modelo, Command
0400, cabecera y siete lecturas. Se conservan la comprobacion de
Transactions Pending y el recibo AMD-Vi. Se rechaza cualquier puente.
Este ensayo comprueba dos instantes en una topologia virtual fija.
No garantiza exclusion frente a cambios en caliente o trafico entre pares.

El [informe](../../Reports/usb11.json) coteja el ELF, el contenido de
la ESP virtual, la secuencia de escrituras PCI desde la entrada y la
traza AMD-Vi. Los 33 casos incluyen dos series de 1024 ciclos de teclado
y raton con el mismo diario de 2576 palabras. Los controles de identidad
distinta, BME activo y nuevo hermano simulan lecturas PCI en copias del
ELF tras una baja forzada. Cada uno exige KFTZ, una invalidacion, cero
handles, cero hojas de cliente y cero hojas DMA. La rama virtual con
funciones 0,1,3,4 y sus variantes incompleta y ampliada deben parar en
KP! antes de cualquier escritura PCI del kernel.

En cuatro arranques adicionales se cotejan los bloques TCG de la baja
terminal, las tablas vacias, la raiz del BSP y la parada de los AP.
El borrado y la recarga de CR3 son locales. Las muestras de reposo de
once AP no sustituyen acuses remotos. El caso positivo de la 10 y este
resultado pertenecen a imagenes distintas.

## Cuotas y bloqueo de METAL

El [manifiesto](../../kernel/manifest.json) registra 8070 B de codigo de
Ring 0, 3993 B criticos y 57344 B de datos. Quedan 122 B de codigo,
103 B criticos dentro de ese margen y cero bytes de datos. La 11 no
usa la ampliacion del perfil input_bridge.

El RID fisico 2B03 queda fuera de las 128 entradas de la pagina DTE.
El [modelo de tablas](../../tools/platform/dte_plan.py) coloca los cinco
miembros en tablas privadas sin compartir bases. Con 1, 2, 4 u 8
segmentos necesita respectivamente 348, 352, 360 o 120 KiB para ese
grupo. El ultimo valor es hipotetico, sin soporte de segmentacion
confirmado. Solo las tablas exceden la cuota. El modelo de 144 KiB
del inventario global tiene otro alcance.

El [arranque 10](../../Reports/metal-839d0ab.json) mostro BME 108.
Siguen sin acreditarse aislamiento, drenaje y entrega del grupo. La
[regla fisica](../Rule-RING0.md) impide usar las escrituras PCI y el
reset del banco en esa rama. Conservar la opcion 7 de la 10. Ningun
ELF de este banco se publica en la EFI fisica.

El inventario cotejado tampoco ofrece un atajo por USB A. Su RID
0300 excede 127 y su rama carece de aislamiento confirmado. Para
USB B se necesita un diseno de tablas distinto y evidencia de entrega
del grupo. En paralelo, integrar la retirada con el driver y exigir un
acuse de cada CPU que pudo usar el dominio antes de reciclarlo.

## Reproduccion

    python -B -m tools usb11 --review
    python -B -m tools usb11
    python -B -m unittest tools.input.test_usb11
    python -B -m tools metal_status --media A:/

El primer comando reconstruye dos veces y coteja el informe. El segundo
ejecuta los 37 arranques en build/host. El ultimo solo lee el medio y
devuelve 2 mientras el cierre 0.2 sigue pendiente.
