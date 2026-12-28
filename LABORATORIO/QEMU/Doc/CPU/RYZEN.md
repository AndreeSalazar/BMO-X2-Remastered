# Ryzen 5 5600X. Preparacion de memoria y rutas

La sonda ryzen_probe reproduce en QEMU un [inventario filtrado](../../Reports/ryzen-host.json)
de esta placa. Sirve para decidir si caben las tablas y que evidencia
falta para entregar xHCI al driver Rust. El programa NASM termina con
IF=0 en HLT. El perfil unificado sigue utilizando su propio mapa Q35.

## Memoria autorizada

| Concepto | Coste | Uso |
|---|---:|---|
| Entrada | 104 B | Validar entrega, EFR de captura y parada |
| Grupos | 288 B | Recorrer padres, formar mascaras y calcular paginas |
| Fuentes | 207 B | Cruzar tres origenes y ocho candidatos INTx |
| Preparacion | 108 B | Calcular bases privadas y limpiar todas las DTE |
| Total RX critico | 707 B | Una pagina mapeada, 3389 B sin ocupar |
| Estado RW/NX | 4096 B | 816 B usados, 1232 B libres, 2048 B de pila propia sin llamadas |
| BSS RW/NX | 147456 B | 36 paginas, 4608 entradas de 32 B |

El ELF mide 9440 B. La BSS se reserva en RAM al cargarlo. En total,
152 KiB de paginas del ELF contando RX y 148 KiB de datos. El ensayo
normal registro 4.9688 s de CPU del proceso QEMU hasta la captura,
incluidos firmware y emulacion. Sin medida de CPU exclusiva del kernel,
vatios o temperatura. Coste adicional en el ELF unificado de 0 B.

Para cada RID de 16 bits, el segmento es RID >> 13. El indice local es
RID & 8191. Se cobran 128 entradas por pagina, sin compartir las bases
de segmentos vacios. Se usa el modelo de segmentacion de
[AMD IOMMU, seccion 2.2.2.3](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf#page=76).
Las 39 funciones, la unidad RID 2, las fuentes especiales y el destino
de alias 165 suman 42 indices distintos. Con 1, 2, 4 y 8 segmentos se
necesitan respectivamente 87, 88, 90 y 36 paginas. Con ocho quedan
7 + 23 + 1 + 1 + 1 + 1 + 1 + 1. Ahorro de 204 KiB frente a la tabla
lineal para este conjunto. El inventario no incluye todos los RID que
podrian aparecer. Para cubrir densamente el MCFG se requiere 1 MiB
y para el rango completo de IVRS, 2 MiB.

El [ELF](../../kernel/ryzen/boot.asm) valida la base fisica del cargador
y calcula las ocho bases dentro de su propia BSS. Tras exigir 36 paginas
exactas limpia los cuatro qword de cada entrada y fija solo V. No hay
punteros de la captura usados como direcciones. La unidad no recibe
ninguna base. Antes de programarla falta confirmar EFR en vivo, los
limites admitidos por segmento, huecos, alias, altas, invalidaciones,
proteccion de IRQ y drenaje. Esta reserva excluye las futuras tablas
de traduccion, colas y tablas de remapeo de interrupciones.

## Ramas y fuentes

El inventario requiere padres anteriores de clase puente, buses y
rutas univocos, cobertura IVHD y dos xHCI conocidos. Las mascaras
indexan filas ordenadas por RID. Agrupar por puerto conserva hermanos y
descendientes incluso cuando cambian de bus. Sin evidencia de ACS y
del aislamiento entre puertos pueden existir dependencias adicionales.
Son conjuntos que impiden una concesion individual. La
[explicacion de grupos PCI](https://docs.kernel.org/6.9/driver-api/vfio.html)
describe los efectos de puentes y dispositivos multifuncion.

| xHCI | Puerto | Miembros con puerto | Otros recursos observados |
|---|---|---:|---|
| 03:00.0 | 00:01.3 | 9 | SATA, cinco puentes descendientes y red |
| 2b:00.3 | 00:08.1 | 5 | Dos funciones adicionales del SoC y audio |

Las dos IVHD concuerdan. El IOAPIC 13 tiene base GSI 0 y origen RID 160.
El IOAPIC 14 tiene base 24 y origen RID 1. HPET 0 comparte el RID 160.
El origen se busca por tipo e identificador. El orden de IVHD puede cambiar.
Las sustituciones ISA del MADT no resuelven una ruta PCI.

El [lector del anfitrion](../../tools/amd/ryzen_prt.py) coteja la suma y huella
de la copia DSDT de Windows. Reconoce exclusivamente dos dispositivos,
sus _ADR, sus hijos y la rama PICM de sus metodos
[_PRT](https://uefi.org/specs/ACPI/6.6/06_Device_Configuration.html#prt-pci-routing-table).
Solo admite paquetes directos para dispositivo cero con todas las
funciones. No ejecuta AML. Un cambio de firmware obliga a revisar la
estructura antes de reutilizar el perfil.

| Puente e hijo | Paquete APIC | GSI candidatos para INTA, B, C, D | Indices relativos a 24 |
|---|---|---|---|
| GPP2 / PTXH | AR03 | 32, 33, 34, 35 | 8, 9, 10, 11 |
| GP13 / XHC0 | AR14 | 37, 38, 39, 36 | 13, 14, 15, 12 |

La sonda limita esos indices al intervalo 0..15 de este ensayo y
rechaza duplicados. El limite no se deduce del hardware.
La [sonda 17](../Metal/SONDA-17.md) leyo en 2B:00.3 el pin PCI 3,
INTC. En _PRT corresponde al indice 2. Para GP13, si PICM selecciona
AR14, corresponde a GSI 39. En la otra rama, PD14 enumera LNKF, LNKG,
LNKH y LNKE. Para INTC, el cero es el indice de recurso de LNKH.
No representa el GSI cero. El [cotejo de HOST](../../tools/amd/metal17.py)
lee ambas ramas sin ejecutar AML. `python -B -m tools test_ryzen --live`
exige la DSDT conocida y rechaza cambios de enlace, pin y descriptor.

La [sonda 18](../Metal/SONDA-18.md) comprueba una entrada candidata.
Falta verificar el modelo seleccionado en ese arranque, la polaridad,
el disparo, el destino, la entrega y la retirada. Mantener la ruta sin
confirmar aunque coincidan las dos lecturas de la entrada enmascarada.
Windows enumera ocho recursos de interrupcion por xHCI. No se copian
sus numeros a la imagen ni se infiere de ellos el pin, un vector o
una prueba de remapeo MSI/MSI-X.

## Semaforos y reproduccion

- Verde en host para el cruce de la captura, los dos paquetes y las
  tres fuentes. Verde en QEMU para los [12 casos](../../Reports/ryzen.json)
  y seis mutaciones de binario. El banco lee por QMP las dos mascaras,
  tres origenes, ocho indices, ocho bases y 147456 B de tablas.
  Dos casos aceptan la preparacion, incluido el orden IVHD permutado.
  Los otros diez dejan la BSS de tablas a cero. La traza registra
  cero escrituras MMIO de configuracion AMD-Vi.
- Amarillo para cobertura futura y separacion real de las ramas. El
  carril critico de IRQ requiere confirmar un pin o un mensaje remapeado.
- Rojo para activar DMA, transferir permisos al driver, instalar esta
  imagen en metal o congelar el nucleo con estos datos.

Desde la raiz, con las dependencias del banco Q35 disponibles, ejecutar
`python -B tools/review_ring0.py` para cotejar contratos sin arrancar.
`python -B -m tools ryzen_bench` repite QEMU y deja resultados en build.
`python -B -m tools test_ryzen --live` vuelve a leer ACPI sobre las filas
registradas. Para consultar tambien PnP en la maquina de origen, usar
`powershell.exe -NoProfile -File tools/amd/ryzen_topology.ps1 | python -B -m tools test_ryzen --pnp`.
Para renovar la evidencia, usar `python -B -m tools ryzen_inventory --record` como receptor.
Una captura modificada no pasa la huella del manifiesto.
