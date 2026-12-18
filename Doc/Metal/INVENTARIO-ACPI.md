# Inventario del perfil integrado de entrada

Estado `qemu`. El [servicio Rust](../Dispositivos/ENTRADA-IPC.md) necesita un reloj,
una linea INTx y un dominio DMA para su controlador. El [ELF](../../kernel/manifest.json)
bajo `input_pair` obtiene esos recursos antes de lanzar los clientes.
Ningun cliente recibe puertos PCI, tablas ACPI ni una operacion nueva.
Se conservan WAIT e INVOKE.

## Orden de admision en el bus raiz

1. [NASM](../../kernel/input/acpi.inc) confia en las respuestas de Limine
   base 4 para HHDM, mapa y RSDP. Con IF=0 y la pila del BSP limita el
   mapa a 1024 tramos ordenados sin solapamientos ni desbordamiento.
   Cada lectura de tabla debe caber en una sola zona de tipo 2, 3 u 8.
   Verifica las dos sumas del RSDP, XSDT de hasta 128 enlaces y cada
   SDT hasta 65536 B. Exige una MADT, una HPET y una IVRS.
2. MADT debe declarar un BSP xAPIC, compatibilidad PIC y un IOAPIC.
   Se reserva su ventana para excluir alias. No se programa IOAPIC.
   [PCI](../../kernel/input/pci.inc) recorre 256 funciones del bus cero
   por CF8/CFC. Omite el fabricante ffffh. En cada funcion presente
   comprueba el tipo de cabecera sin el bit multifuncion. Rechaza todo
   tipo distinto de cero, incluido un puente vacio. Examina la clase
   antes de elegir por modelo. Exige un unico xHCI 1b36:000d, clase
   0c0330, pin A, BAR de 64 bits alineado a 16 KiB e IRQ 9 a 11.
   La linea que entrega
   el firmware debe coincidir con una entrada ISA de MADT con GSI
   identico y flags 13. Solo se abre su bit del PIC durante WAIT.
   El manejador comprueba el registro de servicio antes del acuse.
3. Exigir bloques IVHD 10h y 11h concordantes en funcion, capacidad
   y base, segmento cero y una seleccion explicita del RID de xHCI en
   cada bloque. Se omiten registros 48h de ocho bytes. Se rechazan
   rangos y alias. Se contrasta la unidad 1022:1419 con su capacidad
   PCI 0fh y su base. El formato admitido sigue la
   [construccion de IVRS de QEMU](https://github.com/qemu/qemu/blob/master/hw/i386/acpi-build.c)
   y su [dispositivo AMD-Vi](https://github.com/qemu/qemu/blob/master/hw/i386/amd_iommu.c).
4. Comprobar ancho fisico con CPUID y separar cinco ventanas de
   16 KiB entre si. Solo admitir huecos o memoria reservada de tipo 1.
   Desactivar bus master antes de publicar la tabla de dispositivos.
   Una pagina contiene 128 entradas de 32 B. El mismo RID indexa la
   DTE y la primera invalidacion. El driver solo ve tres paginas del
   BAR. Las vistas de AMD-Vi, HPET y xAPIC son supervisoras UC y NX.
5. Tras CR3 cotejar la base local con IA32_APIC_BASE, el ID del BSP,
   la identidad HPET, periodo de 10 ns y comparador 2 con MSI antes
   de activar el dominio. El prefijo 0xfee00000 del mensaje MSI lleva
   el ID del BSP. Las direcciones virtuales son internas al contrato.
   [Capstone](../../tools/input/input_contract.py) comprueba las llamadas, los
   retornos y los inmediatos del ELF contra las antiguas bases fisicas.

## Coste y evidencia reproducible

| Modulo | Bytes RX | Fallo que evita |
|---|---:|---|
| inventory | 821 | Leer punteros sin rango, tablas ambiguas o con suma incorrecta |
| find_usb | 247 | Entregar una funcion distinta o fuera de la tabla |
| check_ivrs | 321 | Asociar el USB a una unidad que no lo cubre |
| check_windows | 383 | Publicar ventanas solapadas o un RID fijo |

Las tres rutinas auxiliares usan como maximo 8 B de pila sin anidacion.
Los cuatro modulos ocupan 1772 B. De ellos 27 B preparan los destinos
de [confirmacion AMD-Vi](../Dispositivos/ENTRADA-IPC.md#confirmacion-de-amd-vi).
El inventario ocupa 96 B en la pagina de estado existente.
El recorrido se hace al arrancar. El filtro cuesta hasta dos lecturas
PCI adicionales por funcion presente (tipo y clase), sin anidar llamadas. No se repite por evento ni al
reiniciar el driver. CPU por modulo, vatios y temperatura sin medicion.

Ejecutar `python -B -m tools input_bench`. El [monitor](../../tools/input/input_inventory.py)
vuelve a leer la RAM fisica por QMP, compara tablas, PCI, hojas y orden
de invalidacion. El [banco](../../tools/input/input_bench.py) contrasta la traza
de traducciones con la funcion y el marco de cada generacion.

| [Caso](../../Reports/input.json) | RSDP | AMD-Vi | xHCI | BAR | IRQ |
|---|---|---|---|---|---:|
| persistent | 0x777e014 | 00:02.0 | 00:05.0 | 0xc000000000 | 10 |
| relocated | 0x7b7e014 | 00:03.0 | 00:06.0 | 0x800000000 | 11 |

- Verde en QEMU para ambos arranques del mismo ELF. Se cambia el ancho
  fisico a 39 bits y se ocupa la ranura 2 con pci-testdev. La variante
  de reinicio tambien pasa en ambas configuraciones.
- Verde para el rechazo sin actividad de dominio. Dos CPU, ausencia de
  HPET o IVRS dan KA!. Dos xHCI o RID fuera de cupo dan KP!. Los
  controles del anfitrion alteran la solicitud RSDP, el acumulador de
  suma o un enlace (KA!), el RID buscado en IVRS (KI!) o una base en la
  comprobacion de alias (KW!). El firmware se conserva intacto.
- Amarillo para IRQ9 y reubicacion fisica de xAPIC, HPET y AMD-Vi.
  Sus bases coincidieron en ambas maquinas. La ventana del BAR depende
  del modelo admitido. El monitor comprueba su tamano sin redimensionar
  el BAR desde el kernel.
- Rojo para metal, SMP, puentes generales, grupos DMA con alias y rutas generales
  de PCI. La linea PCI y MADT no demuestran el cableado de otro equipo.
  Quedan fuera AML, _PRT, remapeo de interrupciones y drenaje ante una
  caida arbitraria. El perfil USB aislado conserva su mapa de regresion.

## Topologias rechazadas por input_pair antes de DMA

Con el ELF de c42ab83, un segundo modelo de xHCI en el bus raiz
quedaba fuera de la busqueda por fabricante. QEMU registro la
invalidacion de la DTE del primer controlador. Los puentes con un
controlador en la raiz se rechazaban despues, al comprobar IVRS.
El ELF actual toma las tres decisiones en PCI antes de llegar a IVRS.

| Caso | Evidencia QMP con el mismo ELF | Resultado exigido |
|---|---|---|
| bridged | Solo xHCI en bus secundario | KP! |
| mixed_bridge | Un xHCI en la raiz y otro tras el puente | KP! |
| empty_bridge | Un xHCI en la raiz y un puerto sin hijos | KP! |
| other_xhci | 1b36:000d y 1033:0194 en la raiz | KP! |

El [monitor](../../tools/input/input_inventory.py) consulta los dispositivos
reales de la maquina virtual. El [banco](../../tools/input/input_bench.py)
exige HLT y ausencia de escrituras MMIO de AMD-Vi, invalidaciones,
traducciones y fallos DMA. El [revisor](../../tools/input/input_review.py)
comprueba la identidad del ELF y el registro de cada topologia.
La imagen de bus raiz mantiene estos rechazos incluso si hay memoria libre.

## Grupo exclusivo en Q35

El perfil separado `input_bridge` se construye con `--bridge`. Su
[recorrido](../../kernel/input/bridge.inc) inspecciona los 512 selectores
de los buses 0 y 1 una vez al arrancar, con IF=0. Admite un puerto PCIe
1b36:000c de clase 060400 con buses primario 0, secundario 1 y subordinado
1. Rechaza xHCI en raiz, otro puerto o cualquier funcion en el bus 1
salvo 01:00.0, de clase 0c0330 y modelo 1b36:000d. No hay concesiones
parciales dentro de un grupo compartido. La topologia PCI es estatica.
Solo se permite conectar o desconectar perifericos USB.

La [ruta](../../kernel/input/route.inc) comprueba que el puerto reenvia
memoria y bus master, que coincide el pin A y la IRQ, y que el BAR cabe
en su ventana no prefetch. El BAR de 16 KiB esta alineado y la ventana
tiene granularidad de 1 MiB. El [filtro IVRS](../../kernel/input/pci.inc)
exige en cada IVHD una seleccion del puerto y un solo rango 0100h a
01ffh sin atributos. Solo admite otras selecciones directas de raiz y
el registro especial conocido del IOAPIC de Q35. Rechaza alias, rangos
distintos y selectores individuales del bus secundario.

| Medida antes de ampliar | Resultado |
|---|---|
| RID observado de 01:00.0 | 256, desplazamiento 8192 B |
| Minimo para direccionar solo ese RID | 3 paginas, deja sin cubrir 384 a 511 |
| Cobertura completa desde cero | 512 x 32 B = 16384 B, cuatro paginas |
| Cambio sobre el perfil raiz | 12288 B mas de tabla y 269 B mas de codigo |

El mismo RID de 16 bits llega a la DTE y al comando de invalidacion.
El [verificador](../../tools/input/bridge_contract.py) coteja el campo de tamano
3, la ruta, los rechazos y la publicacion. El banco contrasta en QMP
las cuatro paginas completas. Una entrada apunta a la PT del dominio 1.
Las otras 511 conservan los cuatro qwords (1, 0, 0, 0), sin permisos.
El [modelo AMD-Vi](https://github.com/qemu/qemu/blob/master/hw/i386/amd_iommu.c)
distingue la validez de la entrada de la validez de su traduccion.
La traza debe identificar solo a 01:00.0. Se verifican la base y
longitud programadas y la IOVA del unico marco en cada generacion.

- Verde en [QEMU](../../Reports/input-bridge.json) para puerto en 00:05.0
  y 00:06.0, reinicio y retirada. `shared_group` agrega 01:00.1,
  `two_ports` agrega otro puerto y `no_bridge` elimina el puente.
  Se exige KP! sin programar el dominio. `bad_rid` altera el extremo
  superior esperado por el ELF de prueba y exige KI!. En `bad_window`
  el control sustituye solo la lectura de la ventana por un valor que
  excluye el BAR y exige KP!. Ninguna sonda modifica el firmware.
- Amarillo para el coste de CPU del inventario y para generalizar a
  otras funciones, buses y lineas. No hay recorrido PCI por evento.
- Rojo para metal, grupos compartidos, puentes anidados, cambios PCI
  en caliente y alias. No se certifican ACS, trafico entre dispositivos
  ni drenaje fisico. Este ensayo no autoriza los controladores Ryzen.

~~~powershell
python -B -m tools input_bench --bridge --record
python -B -m tools input_review --bridge
~~~

## Contraste con el anfitrion Ryzen

El [inventario PCI](../../Reports/pci-host.json) esta en estado host.
La [consulta de Windows](../../tools/platform/usb_topology.ps1) lee modelo,
[bus](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-busnumber),
[direccion PCI](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/ne-wdm-device_registry_property)
y ruta. La palabra alta de la direccion da el dispositivo y la baja
la funcion. Se contrasta el ultimo salto de la ruta. El programa
[de revision](../../tools/platform/pci_review.py) coteja MCFG e IVRS con dos
lecturas ACPI. Se limita a la forma observada en este equipo.

~~~powershell
./tools/platform/usb_topology.ps1 | python -B -m tools pci_review --record
~~~

MCFG contiene una ventana del segmento 0 para buses 0 a 127. Los
[formatos de IVHD](https://github.com/acpica/acpica/blob/master/source/include/actbl2.h)
10h y 11h coinciden en unidad, capacidad, base y rangos. Ambos RID USB
caen en 0008h..fffeh. Hay ademas un rango con alias ff00h..ffffh
hacia 00a5h. Los rangos se solapan lejos de estos dos RID. El analisis
omite los destinos especiales 48h. No establece grupos de aislamiento.
Los controles rechazan tamano cero, truncamientos, rango abierto,
ruta inconsistente y BDF repetida.

| Modelo | BDF hexadecimal | RID decimal | Paginas de tabla hasta ese RID | Incremento sobre 1 pagina |
|---|---|---:|---:|---:|
| 1022:43BC | 03:00.0 | 768 | 7 | 24 KiB |
| 1022:149C | 2b:00.3 | 11011 | 87 | 344 KiB |

Para una tabla lineal de entradas de 32 B, el indice se calcula como
(bus << 8) + (dispositivo << 3) + funcion. Se requieren al menos
1 + piso(RID / 128) paginas. Para ambos indices juntos son 348 KiB,
sin sumar las dos filas. Es una cota de representacion. La plataforma
puede exigir mas cobertura. El inventario cuesta 0 B al kernel y se
ejecuta solo en el anfitrion. CPU, potencia y temperatura sin medir.

### Capacidad de la tabla en Ryzen

El [calculador local](../../tools/platform/dte_plan.py) genera en RAM del anfitrion
tablas de denegacion para los dos RID, verifica limites y reconstruye
cada RID a partir de segmento y desplazamiento. Las huellas y costes
quedan en [pci-host.json](../../Reports/pci-host.json). El sustrato son
entradas de 32 B y paginas de 4096 B. Se cobra al menos una pagina por
segmento sin superponer bases. Los calculos siguen la [especificacion
AMD, seccion 2.2.2.3](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf#page=76).

| Segmentos | Paginas de cada segmento para ambos RID | Coste de tabla |
|---:|---|---:|
| 1 | 87 | 348 KiB |
| 2 | 87, 1 | 352 KiB |
| 4 | 87, 1, 1, 1 | 360 KiB |
| 8 | 7, 23, 1, 1, 1, 1, 1, 1 | 144 KiB |

El firmware anuncia ocho segmentos. Se exige IVInfo.EFRSup y se lee
la [copia EFR del bloque 11h](https://github.com/torvalds/linux/blob/master/drivers/iommu/amd/init.c)
en el desplazamiento 24. El [campo DevTblSegSup](https://github.com/freebsd/freebsd-src/blob/main/sys/x86/iommu/amd_reg.h)
en los bits 39 y 38 vale 3. Con ocho segmentos, 11011 cae en el segundo,
indice 2819. El primero conserva el RID 768. Se ahorrarian 204 KiB
frente a la tabla lineal. Es una proyeccion para estos dos indices.
Cubrir de forma densa todos los buses MCFG costaria 1 MiB y llegar
al final del rango IVRS, 2 MiB. No se suman estos escenarios.

- Verde en host para el calculo, los limites de pagina y la denegacion
  inicial. Se rechazan RID duplicados, truncados o destino de alias,
  permisos residuales y segmentos cortos. El informe conserva cero permisos.
- Amarillo para la capacidad anunciada. Pendiente leer EFR en la propia
  maquina desde BMO, comprobar los segmentos, alias y grupos completos.
  La herramienta no programa la IOMMU. Coste nuevo en el kernel de 0 B.
- Rojo para instalar estas tablas con el presupuesto de Q35. Incluso
  el modelo menor excede en 128 KiB las cuatro paginas del puente.

- Verde en QEMU para el rechazo temprano de `bridged`. QMP encuentra
  xHCI en un bus secundario. La traza da KP! sin programar el dominio.
- Amarillo en host para la correlacion parcial PnP, MCFG e IVRS.
- Rojo en metal. Antes de habilitar DMA hay que resolver seleccion de
  BSP, puentes, alias, grupos, enrutamiento de IRQ y confirmacion de
  retirada en AMD-Vi. Ni la pertenencia al rango ni la simulacion de
  un puente autorizan a entregar el controlador.


### Reproduccion del inventario completo observado

La [sonda Ryzen](../CPU/RYZEN.md) extiende el calculo a las 39 funciones
presentes y coteja las entradas especiales de IVHD con MADT y HPET.
La copia de DSDT permite enumerar ocho rutas INTx candidatas.
La reserva de 148 KiB pertenece solo al ensayo en QEMU. Las imagenes
USB conservan su presupuesto y siguen pendientes de validacion fisica.
