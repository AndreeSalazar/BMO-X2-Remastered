# Inventario del perfil integrado de entrada

Estado `qemu`. El [servicio Rust](ENTRADA-IPC.md) necesita un reloj,
una linea INTx y un dominio DMA para su controlador. El [ELF](../kernel/manifest.json)
bajo `input_pair` obtiene esos recursos antes de lanzar los clientes.
Ningun cliente recibe puertos PCI, tablas ACPI ni una operacion nueva.
Se conservan WAIT e INVOKE.

## Orden de admision

1. [NASM](../kernel/input/acpi.inc) confia en las respuestas de Limine
   base 4 para HHDM, mapa y RSDP. Con IF=0 y la pila del BSP limita el
   mapa a 1024 tramos ordenados sin solapamientos ni desbordamiento.
   Cada lectura de tabla debe caber en una sola zona de tipo 2, 3 u 8.
   Verifica las dos sumas del RSDP, XSDT de hasta 128 enlaces y cada
   SDT hasta 65536 B. Exige una MADT, una HPET y una IVRS.
2. MADT debe declarar un BSP xAPIC, compatibilidad PIC y un IOAPIC.
   Se reserva su ventana para excluir alias. No se programa IOAPIC.
   [PCI](../kernel/input/pci.inc) recorre 256 funciones del bus cero
   por CF8/CFC. Exige un unico xHCI 1b36:000d, clase 0c0330, pin A,
   BAR de 64 bits alineado a 16 KiB e IRQ 9 a 11. La linea que entrega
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
   [Capstone](../tools/input_contract.py) comprueba las llamadas, los
   retornos y los inmediatos del ELF contra las antiguas bases fisicas.

## Coste y evidencia reproducible

| Modulo | Bytes RX | Fallo que evita |
|---|---:|---|
| inventory | 940 | Leer punteros sin rango, tablas ambiguas o con suma incorrecta |
| find_usb | 219 | Entregar una funcion distinta o fuera de la tabla |
| check_ivrs | 339 | Asociar el USB a una unidad que no lo cubre |
| check_windows | 356 | Publicar ventanas solapadas o un RID fijo |

Las tres rutinas auxiliares usan como maximo 8 B de pila sin anidacion.
Los cuatro modulos ocupan 1854 B. Al sustituir las rutas anteriores el
coste neto es 1662 B de codigo y 96 B en la pagina de estado existente.
El recorrido se hace al arrancar. No se repite por evento ni al
reiniciar el driver. CPU por modulo, vatios y temperatura sin medicion.

Ejecutar `python -B tools/input_bench.py`. El [monitor](../tools/input_inventory.py)
vuelve a leer la RAM fisica por QMP, compara tablas, PCI, hojas y orden
de invalidacion. El [banco](../tools/input_bench.py) contrasta la traza
de traducciones con la funcion y el marco de cada generacion.

| [Caso](../Reports/input.json) | RSDP | AMD-Vi | xHCI | BAR | IRQ |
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
- Rojo para metal, SMP, puentes, grupos DMA con alias y rutas generales
  de PCI. La linea PCI y MADT no demuestran el cableado de otro equipo.
  Quedan fuera AML, _PRT, remapeo de interrupciones y drenaje ante una
  caida arbitraria. El perfil USB aislado conserva su mapa de regresion.
