# Sonda 13. Memoria para el inventario USB del Ryzen 5 5600X

**Solo Q35. METAL bloqueado.** El perfil usb13 integra la reserva de
tablas con el driver Rust, el lector y la barrera de [la 12](SONDA-12.md).
El propietario autorizo crecer cuando el modelo lo requiera. La excepcion
se limita a las paginas DTE de este inventario y no se hereda en otras
imagenes. El medio fisico conserva el menu de la 10.

## Cuanto cuesta y por que

La [medicion previa en la placa](../../Reports/metal-e007276.json) mostro
24h paginas con 1200h entradas de denegacion. El EFR observado coincide
con el inventario del firmware y anuncia ocho segmentos. Esa sonda preparo
memoria privada y no publico las bases en AMD-Vi. La 13 tampoco programa
segmentos fisicos.

La [comprobacion del modelo](../../tools/input/usb13.py) exige los nueve
RID inventariados de la rama A y los cinco de B. Compara cuatro opciones
con tablas contiguas independientes y una pagina minima por segmento.
El coste corresponde a estas dos ramas. No acredita cobertura de todos
los dispositivos del sistema.

| Segmentos | Paginas DTE | DTE | Datos totales |
| ---: | ---: | ---: | ---: |
| 1 | 87 | 348 KiB | 400 KiB |
| 2 | 88 | 352 KiB | 404 KiB |
| 4 | 90 | 360 KiB | 412 KiB |
| 8 | 36 | 144 KiB | 196 KiB |

Los 120 KiB de la 12 eran el minimo estimado solo para B. Incluir A
exige siete paginas en el primer segmento, frente a una para B solo.
El segundo segmento ocupa 23 paginas y los seis restantes una cada uno.
Para 2B03h el desplazamiento en la reserva es 29 paginas mas 96 bytes.

Se sustituye la pagina DTE de la 12 por 36. El aumento neto es de
35 paginas o 140 KiB. Los otros 52 KiB de datos no cambian. El
[manifiesto](../../kernel/manifest.json) limita usb13 a 200704 B de
datos, 8171 B de codigo medido y 4094 B criticos incluidos. La imagen
completa ocupa 58 marcos con clientes y codigo. Los demas perfiles
conservan su cuota.

## Comprobaciones

| Marco de la imagen | Uso |
| --- | --- |
| 15 | Cola AMD-Vi |
| 16 a 51 | Reserva DTE de 4608 entradas |
| 52 | Tabla de paginas de E/S |
| 53 | DMA inicial |
| 54 a 56 | Lector y marco de recambio |
| 57 | Codigo auxiliar |

El verificador comprueba las longitudes ELF, las 4608 entradas iniciales,
la IDT reubicada y ambos extremos de cada segmento. Las pruebas con QMP
leen la reserva completa en las ejecuciones que llegan a la raiz privada.
Solo el RID virtual 0028h puede apuntar a la tabla de E/S. En Q35 se
publica una pagina sin segmentacion. Las otras 35 permanecen privadas.
Tras la baja se comprueban por separado las hojas y el recibo AMD-Vi.
Los rechazos anteriores a la raiz se comprueban por traza.

El [informe](../../Reports/usb13.json) distingue la reserva del modelo
de la configuracion real del banco. Para reproducir desde la raiz

    python -B -m tools usb13
    python -B -m tools usb13 --review
    python -B -m unittest tools.input.test_usb13
    python -B -m tools metal_status --media A:/

El primer comando ejecuta los arranques virtuales. La revision reconstruye
dos veces y coteja el informe. El ultimo lee el medio y devuelve 2
mientras siga bloqueado METAL.

## Siguiente comprobacion

Antes de conceder DMA hace falta verificar la capacidad y configuracion
de segmentacion del IOMMU de la placa, controlar las rutas y alias
restantes y demostrar entrega exclusiva de la rama completa con drenaje
e IRQ bajo control. BME 0108h y las lagunas de ACS siguen pendientes.
Si cambia el inventario o se descarta la segmentacion, rechazar esta
reserva y volver a medir. No aplicar automaticamente otra cuota.
