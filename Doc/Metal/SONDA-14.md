# Sonda 14. Capacidad y configuracion de AMD-Vi en la placa

Seleccionar manualmente la opcion 8 de BMO-X2_R y fotografiar el panel
completo, incluso si se detiene antes de fase 09. El menu mantiene las
siete entradas anteriores y espera una eleccion. No se necesita cambiar
la BIOS. Se cotejaron la [foto del Ryzen](../../Reports/metal-0e8dd33.png)
y las [huellas del medio](../../Reports/metal-0e8dd33.json) tras un arranque.
Fase 09, perfil 01. El hardware anuncia ocho segmentos, con uno seleccionado.
EN y BASES en cero indican que la traduccion estaba deshabilitada y
no se observaron bases activas. CHK 11B confirma ambos recorridos.
BME 108 y ACS 11B impiden dar por aislada la rama. BMO concedio cero
permisos DMA. Esto no demuestra que todo el hardware estuviera inactivo.

## Alcance

Variante de lectura de [usb_b](USB-B.md) con el mismo presupuesto de
176 KiB, incluidas las 36 paginas privadas. El [manifiesto](../../kernel/manifest.json)
registra 5000 bytes de codigo, 3803 criticos. Un BSP, sin driver,
sin entrega de IRQ ni DMA. Se conserva la lectura del IOAPIC con
restauracion del selector. No se escribe PCI ni AMD-Vi. Las pruebas
de retirada remota de la 12 y del driver de la 13 siguen separadas.

El primer recorrido coteja las tablas de firmware, la unidad y las dos
ramas. Tras inicializar y revisar las 4608 DTE privadas de denegacion,
la fase 08 vuelve a leer EFR y Control. Ambos deben coincidir con la
primera lectura. Se rechaza una configuracion superior al soporte.
Se leen dos veces los registros de base configurados. No se siguen
punteros del firmware ni se publican las bases de la sonda.

La segunda pasada coteja el puerto 00:08.1 y las 256 funciones del bus
2B. Exige ventana 2B a 2B, modelos esperados, los mismos cinco registros
Command y ausencia de otras funciones. Una diferencia detiene en 08.
La fase 09 indica que se completo la observacion. USB B sigue bloqueado.

## Lectura de la foto

Solo interpretar las filas reutilizadas SEG, EN y CHK en fase 09. En
fases anteriores pueden contener valores del inventario o datos parciales.
Todos los numeros se muestran en hexadecimal.

| Fila | Izquierda | Derecha |
| --- | --- | --- |
| FASE PERFIL | 09 si termina | 01 Ryzen, 00 Q35 |
| SEG MAX CFG | Maximo anunciado por EFR | Cantidad seleccionada en Control |
| EN BASES | Bit de habilitacion de IOMMU | Mascara de registros configurados con valor no nulo por encima del bit 11 |
| CHK DEC | 11B si ambos recorridos concuerdan | Miembros con decodificacion de E/S o memoria |
| B BME ACS | Bus maestro heredado | Miembros sin aislamiento ACS acreditado |
| B PEND N/D | Pendientes observados | Estado desconocido |
| PAG DTE OFF | 24 paginas privadas | 1200 entradas de denegacion |

El bit 8 de las mascaras de grupo corresponde al puente y los bits 0,
1, 3 y 4 a las funciones del bus. BASES usa otro indice, el de segmento.
Un bit presente tampoco valida el contenido de una tabla.

Se usan EFR 39..38 y Control 36..34 con codificacion 0, 1, 2, 3 para
1, 2, 4, 8 segmentos. Control 0 indica habilitacion en su bit bajo.
Registros de base en 0000h y 0100h a 0130h. Ver las
[definiciones de AMD-Vi](https://github.com/freebsd/freebsd-src/blob/main/sys/x86/iommu/amd_reg.h).
La [foto anterior](../../Reports/metal-e007276.json) permite anticipar
08 y 01 con EN cero si el firmware no cambio. Esta combinacion significa
que anuncia ocho, selecciona uno y deja la unidad deshabilitada.

Incluso si aparecen 08 y 08 con EN uno, queda por probar traduccion
real, cobertura de alias, drenaje, control de IRQ y entrega exclusiva.
La estabilidad de Command no certifica propiedad. No congelar la 0.2.

## Reproduccion

    python -B -m tools usb14
    python -B -m tools usb14 --review
    python -B -m unittest tools.metal.test_usb14
    python -B -m tools segment_menu --source A:/
    python -B -m tools segment_menu --media A:/

El [banco](../../Reports/usb14.json) incluye 23 casos. Las variantes
eight, disabled y reserved sustituyen las lecturas por datos sinteticos
y usan memoria privada en Q35. Ninguna se instala. El [ensayo del
menu](../../Reports/usb14-menu.json) verifica la espera manual, siete
pulsaciones de abajo, Enter, el panel final y ausencia de escrituras
PCI desde la entrada. Ambos comandos de menu solo leen el medio.

![Pantalla Q35 del ELF de la opcion 8](../../Reports/usb14.png)
