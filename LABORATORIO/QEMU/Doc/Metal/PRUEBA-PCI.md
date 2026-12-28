# BMO-X2_R en Ryzen. Primera prueba de PCI, DMA e IRQ

**Inventario observado en metal.** La [foto de e8fa91a](../../Reports/metal-e8fa91a.png)
muestra fase 09 y perfil 01. Para la segunda medicion ver [USB B](USB-B.md).

La imagen de inventario termina en una pantalla fija.
Su objetivo es decidir si la plataforma permite preparar el aislamiento
del controlador USB. No arranca el driver, no crea dominios, no emite
handles y no modifica la configuracion de PCI ni de AMD-Vi. Las funciones
pueden haber recibido permiso de bus maestro antes de entrar en BMO.
La ausencia de concesiones nuevas no demuestra que se haya detenido DMA.

## Prueba en la maquina

1. Guardar el trabajo y conservar la unidad de ocho marcas. Usar un
   medio FAT32 de prueba separado, sin archivos de arranque que haya
   que reemplazar. Extraer el ZIP en la raiz manteniendo los directorios.
   Deben quedar exactamente estos destinos del paquete.

   - `EFI/BOOT/BOOTX64.EFI` de 405504 B
   - `limine.conf` de 112 B
   - `entry.elf` de 11032 B

2. Elegir ese medio UEFI x64 en el menu de arranque temporal. El nombre
   visible puede ser el del dispositivo. Si el firmware rechaza el
   cargador, registrar el mensaje. La prueba no requiere editar NVRAM,
   reemplazar Windows Boot Manager ni instalar un controlador en Windows.
3. Fotografiar el panel entero, incluso si se detiene antes de 09.
   Conservar la huella del ELF y la configuracion utilizada junto con
   la foto. Si solo salen ocho bloques se cargo el diagnostico anterior.
   Si se ve un panel de guiones, el dibujo inicial llego a pantalla
   pero no se publico el resumen. Una pantalla vacia carece de resultado.
4. El teclado no responde en esta sonda. Reiniciar el equipo con su
   control fisico para volver al arranque habitual y retirar el medio.

![Referencia de QEMU. Perfil 0](../../Reports/metal-probe.png)

Todos los numeros estan en hexadecimal. La segunda columna de FASE PERFIL
debe indicar 1 en el Ryzen una vez identificada su base MCFG. El valor 0
antes de la identificacion es el inicial. Solo 09 indica fin del recorrido.
FIN / RAMA COMPARTIDA avisa de otras funciones ademas del puerto y xHCI.
FIN / INVENTARIO COMPLETO tambien conserva cero permisos. Ninguno de
estos mensajes certifica un grupo DMA independiente.

| Fase | Ultima operacion en curso o motivo de parada |
|---|---|
| 00 | Excepcion tras instalar la IDT de la sonda. No se reintenta |
| 01 | Preparacion de la pantalla. El primer dibujo usa guiones |
| 02 | Mapa, RSDP, XSDT, limites, sumas o duplicados |
| 03 | Perfil de IVRS, MADT, MCFG o paquetes de la DSDT |
| 04 | Ventanas, PAT, CPU, CR3 o reserva fisica del ELF |
| 05 | Funcion AMD-Vi, base, Enable o diferencia de EFR |
| 06 | Identificador, selector o limite de IOAPIC |
| 07 | Rama A o lectura de ruta en Q35 |
| 08 | Rama B o lectura de rutas en Ryzen |
| 09 | Inventario terminado, sin habilitar IRQ ni DMA |

Si hay rechazo, los ceros de etapas posteriores significan que faltan
lecturas. Para decidir el siguiente paso interesan la foto completa y el
primer codigo de parada, incluso si el equipo tiene otra version de BIOS.

## Que mide la sonda

- **EFR y CTRL** muestran mitades baja y alta de registros de 64 bits.
  Se exige la base PCI cotejada con IVHD y, en Ryzen, Enable en la base.
  Se compara EFR en vivo con la copia IVHD 11h. Los registros 0030h y
  0018h se leen siguiendo la [especificacion AMD IOMMU](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/specifications/48882_IOMMU.pdf).
  El modelo Q35 tiene su propia identidad, requiere hipervisor y permite
  el bit de base a cero exclusivamente para su dispositivo virtual 1419h.
- **IOAPIC MAX** muestra el ultimo indice de cada controlador. Los cuerpos
  de las tres tablas se cotejan byte a byte con los perfiles admitidos.
  Una variacion del firmware puede cerrar el ensayo aunque sea valida.
  La sonda contrasta los puertos y las dos tablas directas AR03 y AR14
  de la [DSDT de referencia](../CPU/RYZEN.md) con sus bytes en memoria ACPI.
  No evalua AML ni cambia el modo APIC del firmware.
- **A y B** corresponden a 00:01.3 y 00:08.1 en esta placa. Se recorre
  cada bus secundario alcanzable y sus 256 posibles funciones. Cada fila
  N ACS DEF cuenta miembros incluido el puerto y cuantos carecen de la
  mascara 1Dh completa en capacidad y control. Se usa como filtro
  conservador para SV, RR, CR y UF de [ACS](https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/pci_regs.h).
  Tambien se cuentan extremos que pueden carecer de esos campos por
  diseno. Un cero en el contador no prueba aislamiento. No se divide
  una rama por intuicion ni se autorizan transferencias entre pares.
- **RID IRQ** muestra el identificador completo y la pareja GSI/pin.
  El byte bajo es Interrupt Pin de PCI, entre 1 y 4. El siguiente es
  el GSI candidato del paquete APIC. En Q35 se contrasta Interrupt Line
  con la topologia admitida. El [contrato ACPI de _PRT](https://uefi.org/specs/ACPI/6.6/06_Device_Configuration.html#prt-pci-routing-table)
  permite rutas que esta sonda rechaza, por ejemplo enlaces dinamicos.
- **BUS, ACS, BME y PUENTES** tienen columnas A y B. BUS empaqueta
  subordinado y secundario. ACS muestra control y capacidad del puerto.
  BME cuenta funciones con bus maestro ya habilitado. PUENTES incluye
  la raiz. La comparacion inicial del anfitrion espera 9 y 5 miembros.
- **MSI** resume el xHCI de cada rama. Los bits 0 y 1 indican MSI y
  MSI-X activos. El 2 indica INTx deshabilitada y el 3 bus maestro.
  Los bits 4 y 5 indican presencia de las capacidades MSI y MSI-X.
- **RTE** muestra parte baja y alta de la entrada candidata. El acceso
  indirecto al [IOAPIC](https://wiki.osdev.org/IOAPIC) guarda y restaura
  IOREGSEL, coteja el selector y lee bajo, alto y bajo. Las dos lecturas
  bajas deben coincidir. No escribe IOREGWIN. La muestra no identifica
  una entrega real, especialmente si xHCI usa mensajes.

## Contrato de memoria y coste

El BSP trabaja con IF y DF a cero, llamadas directas de una profundidad
maxima de 8 B y sin retorno de excepcion. La pila ocupa una pagina. El
marco de excepcion de 64 bits puede incluir codigo de error. Las 32
puertas comparten una parada terminal y la pila del BSP. No hay IST de
recuperacion ante agotamiento de pila. Se prueba la guarda desde una
pila valida. Este contrato es exclusivo del inventario sin cliente.

| Modulo NASM | Bytes RX | Motivo y control |
|---|---:|---|
| Entrada | 187 | Comprobar formato y dimensiones de GOP. Sin framebuffer |
| Inventario | 807 | Validar el prestamo y ACPI. Sin IVRS o perfil distinto |
| Paquetes | 365 | Comparar _ADR, referencia y pines directos. Pin alterado |
| Paginacion | 571 | Restringir UC y excepciones. Guarda y pagina RO |
| Dispositivos | 357 | Comprobar unidad y origen. EFR distinto |
| Rama | 875 | Acotar topologia, BME, ACS y mensajes. Hermano adicional |
| Ruta | 149 | Leer solo indice admitido. Limite reducido |
| Pantalla | 400 | Mostrar resultados incluso al rechazar. Cotejo por pixel |

Los 3711 B de codigo cuentan como criticos. Una pagina RX y ocho de
datos suman 36 KiB de reserva propia. La primera de datos usa 2406 B.
Siguen puertas, guarda sin mapear, pila y cuatro tablas de paginacion.
La pagina UC prestada es supervisora NX y RO para ECAM y AMD-Vi. La
variante RW solo se usa para el selector del IOAPIC. En el recorrido
completo se retira la hoja antes de recuperar brevemente CR3 de entrega
para dibujar. La parada vuelve a CR3 privado sin esa hoja ni pantalla.
Si se rechaza antes del cambio inicial, queda el mapa del cargador.

El framebuffer del cargador aporta una franja de 512 por 456 pixeles.
Con paso 3200 B en QEMU se accede a 356 paginas alineadas de pantalla
por dibujo. Se escriben 933888 B por dibujo, dos veces en el caso normal.
El caso normal consumio 3.625 s de CPU del proceso QEMU hasta la muestra,
incluidos firmware y emulacion. Tiempos de CPU fisica, vatios y grados
sin medir. La imagen de servicios no crece.

## Evidencia y limites

- Verde QEMU para [12 casos](../../Reports/metal-probe.json) y nueve
  mutaciones binarias. En el caso normal se comparan 233472 pixeles,
  la topologia QMP, 2048 entradas de las tablas propias y las puertas.
  Los dos paquetes se prueban tambien con fragmentos de control insertados
  en una variante Q35. Esa variante no sale del banco.
- Verde en metal para la lectura visual de las dos ramas del Ryzen
  en e8fa91a y de las [mascaras de USB B](../Dispositivos/CUARENTENA-PCI.md) en e007276.
  Una revision distinta puede requerir otro perfil.
- Rojo para conceder DMA o IRQ en metal. Las DTE segmentadas estimadas
  para el inventario requieren 144 KiB, mas que los 56 KiB totales
  ordinarios. La excepcion de USB B solo prepara tablas privadas.
  Hace falta resolver cobertura de RID y alias, aislamiento
  de hermanos, remapeo, entrega y retirada de IRQ y drenaje verificado.
  Los ensayos activos USB y DMA en Q35 son independientes del diagnostico.

Con las herramientas del proyecto, ejecutar `python -B -m tools metal_host`
en la placa para comparar las tablas del ELF con Windows. Repetir con
`python -B -m tools metal_bench` para producir el ZIP en build/host.
El banco usa OVMF, Q35 y disco FAT temporal. El ZIP contiene solo los
tres archivos del arranque normal cotejados por SHA-256. Para revisar
sin arrancar usar `python -B -m tools metal_bench --review`.
