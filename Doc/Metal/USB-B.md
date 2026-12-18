# USB B. Medicion de la rama antes de entregar el controlador

## Evidencia de la placa

La [foto del propietario](../../Reports/metal-e8fa91a.png) y su
[transcripcion](../../Reports/metal-e8fa91a.json) acreditan el inventario
anterior e8fa91a en fase 09, perfil 01. Las huellas se leyeron despues
del arranque. No se hereda esa observacion en otro ELF.

El controlador 1022:149C es 2b:00.3, RID 2B03h, bajo 00:08.1. En esta
rama se observaron cinco funciones incluido el puerto, un puente,
dos permisos de bus maestro heredados y cinco resultados incompletos
del filtro ACS. La mascara 38h confirma BME en xHCI. El contador agregado
no identifica al segundo miembro. La ruta INTC apunta al candidato
GSI 39, indice 15 del IOAPIC 14. La entrada estaba enmascarada y no se
observo MSI ni MSI-X activo. CTRL de AMD-Vi tenia el bit 0 a cero.

**Decision del perfil.** Conservar la rama completa sin concesiones.
Una funcion distinta puede compartir mecanismos internos o redirigir
trafico antes de alcanzar la IOMMU. El [modelo de grupos PCI](https://docs.kernel.org/driver-api/vfio.html)
explica este limite. No tratar un RID distinto como prueba de aislamiento.
Con cinco miembros y ACS incompleto queda bloqueado entregar 2b:00.3
por separado. Tampoco se concede toda la rama al driver USB.

## Resultado en metal de USB B

La [segunda fotografia](../../Reports/metal-e007276.png) confirma fase 09,
perfil 01, 24h paginas y 1200h entradas privadas. BME 108h identifica
el puerto y xHCI. El mapa y las carencias ACS coinciden en 11Bh. Los
cinco miembros tienen estado legible y ninguno reporto pendientes en
esa muestra. Cuatro anuncian FLR. Ver [decision de aislamiento y
recuperacion en Q35](../Dispositivos/CUARENTENA-PCI.md).

## Como leer la sonda

![Control Q35 con cuatro funciones bajo un puerto](../../Reports/usb-b.png)

En QEMU un puerto de prueba tiene los mismos numeros de funcion 0, 1, 3
y 4. El bus virtual es 01 y los hermanos son dispositivos de prueba.
El inventario comun lo cuenta en A por ser el unico puerto del banco.
Las cuatro filas nuevas describen la rama objetivo en ambos perfiles.
En el Ryzen la rama objetivo es B. Se exige que modelos, clases, RID y
ruta del controlador coincidan con la placa observada.

Fotografiar la pantalla entera. Los valores se muestran en hexadecimal.
La fase 09 con PAG DTE OFF igual a 24h y 1200h confirma que se revisaron
36 paginas y 4608 entradas. Los exitos parciales no se publican. La
fase 08 en Ryzen o 07 en Q35 tambien puede indicar discrepancia en la
rama, sus contadores, la cobertura, las tablas o la lectura de la ruta.
Para las fases iniciales ver la [guia de arranque](PRUEBA-PCI.md).
El programa se detiene sin teclado y sin habilitar interrupciones.

| Mascara | Miembro fisico | Modelo observado |
|---|---|---|
| 100h | 00:08.1 | 1022:1484 |
| 001h | 2b:00.0 | 1022:1485 |
| 002h | 2b:00.1 | 1022:1486 |
| 008h | 2b:00.3 | 1022:149C |
| 010h | 2b:00.4 | 1022:1487 |

Cada columna de las tres primeras filas usa esos bits. Por ejemplo,
108h identifica el puerto y xHCI, como se observo en la placa. El [registro PCIe](https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/pci_regs.h)
distingue Transactions Pending en Device Status del anuncio de FLR en
Device Capabilities.

| Fila | Izquierda | Derecha |
|---|---|---|
| B BME ACS | Bus maestro habilitado | Falta parte de la mascara 1Dh en capacidad o control ACS |
| B PEND N/D | Transacciones pendientes al tomar la muestra | Sin capacidad PCIe legible para comprobarlo |
| B MAPA FLR | Miembros presentes, debe sumar 11Bh | Soporte anunciado para reinicio individual |
| PAG DTE OFF | Paginas privadas verificadas | DTE sin derechos de lectura o escritura |

Un bit PEND a cero no acredita drenaje. Un bit FLR no autoriza reiniciar
una funcion compartida. Los dispositivos con registro desconocido
siguen bloqueados. La sonda no ordena reset ni cambia BME o ACS.

## Presupuesto y escrituras

La lectura EFR 058F77EF22294A5Ah concuerda con IVHD y admite el modelo
de ocho segmentos de la [especificacion AMD](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf).
Una entrada ocupa 32 B y cada pagina cubre 128 indices. El segmento
es RID >> 13. Cada segmento recibe como minimo una pagina propia. Solo
los cinco miembros costarian 120 KiB. El inventario de 42 indices
distintos, incluidos origenes especiales y destino de alias, requiere
144 KiB frente a 348 KiB lineales. El reparto es 7, 23 y seis veces 1.
El RID 2B03h cae en el segmento 1, indice B03h, desplazamiento 1D060h
desde la primera tabla. El calculo cubre los indices observados. Los
huecos, dispositivos futuros, alias y rangos completos de firmware
siguen pendientes antes de programar una unidad compartida.

| Recurso | Coste | Motivo y limite |
|---|---:|---|
| RX critico | 3803 B | Entrada y mapa, 293 B de margen |
| RX auxiliar | 713 B | 308 B de lectura individual y 405 B de preparacion |
| RX total | 4516 B | Dos paginas RX, 3676 B de margen global |
| Datos comunes | 32 KiB | Estado de 2774 B en su pagina, IDT, guarda, pila y paginacion |
| Tablas privadas | 144 KiB | 36 paginas, excepcion solo para esta sonda |
| Total reservado del ELF | 184 KiB | 176 KiB de datos y 8 KiB RX. Archivo de 13504 B |

El BSP conserva IF y DF a cero. La llamada a record_member usa 8 B de
pila, sin subllamadas. Se lee solo la pagina ECAM supervisora. El indice
se valida antes de escribir las matrices de estado. Los bucles tienen
limite y las mascaras se contrastan con los totales. El auxiliar de DTE
trabaja sin pila, limpia los cuatro qword y pone solo V en cada entrada.
Relee todos los campos, comprueba cinco posiciones y no entrega las bases
al dispositivo. Se retira el hueco UC. La parada tras el recorrido vuelve
a CR3 privado con los marcos 9 a 44 RO/NX y el auxiliar 45 RX.

El panel prestado escribe 1130496 B por dibujo, dos dibujos en caso normal.
El proceso QEMU consumio 3.6406 s de CPU hasta la muestra principal,
incluidos firmware y emulacion. CPU del kernel en metal, vatios y grados
sin medir. El ELF unificado y el inventario anterior conservan sus bytes.

## Pruebas y semaforos

- Verde en QEMU para los [13 casos y cuatro controles](../../Reports/usb-b.json).
  Se leen por QMP todas las DTE y las tablas de CPU. Se rechaza funcion
  adicional, hermano ausente, indice de IRQ excesivo, segmento corto,
  presupuesto excedido y RID final fuera de cobertura. El banco verifica
  282624 pixeles del panel y nueve mutaciones de binario.
- Verde en QEMU para el rechazo KP! del ELF unificado frente al grupo
  de cinco miembros. En otro puerto exclusivo se observa una sola hoja
  DMA, cuatro accesos fuera de rango rechazados, IRQ y recuperacion.
  Tras un reinicio cambia el marco con dos invalidaciones. En el caso
  sin recibo la hoja se retira y quedan cero handles. No se extrapola
  ese comportamiento al grupo compartido.
- Verde en metal para la lectura de las mascaras de e007276. Amarillo
  para la estabilidad entre arranques. Rojo para activar AMD-Vi, DMA, MSI o INTx fisicos
  y congelar el kernel. Falta resolver el aislamiento de pares, los
  permisos heredados, el dominio completo, la retirada y el drenaje.
  Si el silicio no ofrece separacion demostrable, se necesita un
  controlador en un grupo exclusivo o una politica de confianza que
  abarque el conjunto sin ceder el hardware hermano al driver.

Ejecutar `python -B -m tools usb_b_bench` para repetir QEMU y crear el ZIP
en el directorio de trabajo que imprime. `--review` coteja el informe y
el ELF sin ejecutar el invitado. La imagen de prueba lleva el panel USB B.
Para reproducir la instalacion junto a otra entrada ejecutar
`python -B -m tools usb_b_bench --local`. OVMF usa un startup.nsh
temporal fuera de EFI/BMO-X2. El banco comprueba que el cargador y
limine.conf coincidan con los de e8fa91a, exige la misma pantalla del
ZIP y deja las tres huellas y la lectura de QEMU en local.json.
No accede a la unidad del propietario. La prueba de la ruta en OVMF
no confirma la seleccion del firmware real.

La configuracion extraible va en la raiz del medio. No sustituir la
configuracion local de la entrada BMO-X2_R por la del ZIP.
