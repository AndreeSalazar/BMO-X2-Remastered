# BMO-X2_R / Ryzen 5 5600X / BSP 01

## Prueba en placa

La [foto de la placa](../../Reports/metal-5d0b3ae.png) y el
[registro](../../Reports/metal-5d0b3ae.json) cierran la lectura del BSP 01
en metal. Esta guia identifica la copia anterior. Para la sonda 02 usar
[MASTER y APIC 02](SONDA-AP.md).

Elegir BMO-X2_R en el firmware. La [configuracion](../../kernel/boot/ryzen_survey.conf)
muestra el perfil BSP 01 durante dos segundos. La foto debe incluir el
titulo, las diez filas y el final. El panel queda fijo por diseno. Tras
fotografiarlo, reiniciar con el boton fisico y volver al sistema habitual.
La sonda no acepta teclas, no escribe archivos y no envia telemetria.

El [registro del banco](../../Reports/ryzen-survey.json) contiene las huellas
de BOOTX64.EFI, limine.conf y entry.elf bajo EFI/BMO-X2. Despues del
arranque cotejar las tres huellas con el informe antes de atribuir la
foto al perfil. El diagnostico USB B anterior tiene [su propio registro](../../Reports/metal-e007276.json).
Mantener la entrada UEFI existente y el cargador. Para volver a USB B,
restaurar solo entry.elf y limine.conf de la copia previa comprobada y
contrastar otra vez las tres huellas.

## Lectura de las fases

Todos los valores del panel se expresan en hexadecimal. Los campos aun
sin consultar pueden valer cero. Los guiones indican el dibujo inicial.

| Fase | Significado |
|---|---|
| Sin panel | Comprobar seleccion de arranque y entrega GOP. Antes de validar la pantalla solo existe la marca F del banco. |
| 02 | El mapa se acepto. Revisar entrega del RSDP, XSDT, limites, sumas o duplicado de MADT. |
| 03 | Revisar AuthenticAMD, firma 00A20F12, APIC ID 0 y mascaras CPUID. |
| 04 | Revisar presencia y cabecera MADT, banderas y MSR APIC_BASE. Se espera FEE00900 y cero alto. |
| 05 | Entrada MADT no admitida, ID fuera del perfil, duplicado o mascara incompleta. |
| 06 | Revisar disponibilidad y datos de TopologyExtensions en el BSP. |
| 07 | Solo control virtual. La hoja 0Bh no coincide con la geometria requerida. |
| 09 | Lectura terminada. Distinguir HOJA 8000001E de AMD y 0000000B del banco virtual. |

En la placa de referencia se esperan longitud 15Eh, flags 1, doce
LAPIC habilitados (Ch), veinte inactivos (14h), mascara FFFh y dos
IOAPIC. El BSP medido en el anfitrion tiene ID extendido 0, campo
de nucleo 100h, nodo 0 y dos hilos por nucleo. Ver [medicion por
hilo](../../Reports/amd-mp.json) e [inventario ACPI](../../Reports/acpi-host.json).
EDX EXT muestra EDX de CPUID.1 y 80000001h. MAX ECX muestra la ultima
hoja extendida y ECX de 80000001h. Las diferencias son datos de la prueba.

## Contrato y coste

- Verde en QEMU para [13 casos](../../tools/amd/survey_bench.py), dos enlaces,
  siete mutaciones, los pixeles y la parada. En la prueba con 32 posiciones
  QEMU cuenta doce habilitadas y veinte deshabilitadas, pero su hoja virtual
  anuncia otra geometria y se detiene en 07. El control replay sustituye la
  lectura en una copia por datos del anfitrion. Esa copia nunca se instala.
- Verde en metal solo para la lectura fotografiada. La [sonda](../../kernel/cpu/amd/ryzen_5_5600x/diagnostics/survey.inc)
  observa solo el BSP y la tabla de firmware. No solicita MP ni despierta AP.
  No demuestra el estado de los once AP en placa ni el rendimiento de SMT.
- Rojo para instalar el perfil Q35 de servicios o entregar USB B. La sonda
  no crea permisos, toca PCI ni programa AMD-Vi. Los permisos heredados
  del firmware pueden persistir. No hay lectura de MMIO de dispositivos.
- 1741 B RX, 1216 B usados de la pagina de estado y una pagina de pila.
  Reserva total 12 KiB. Se confia en las traducciones del cargador hasta
  HLT. Sin IDT propia, guarda, cambios de CR o recuperacion de excepciones.
  El BSP conserva IF y DF a cero. Las llamadas no se anidan y usan 8 B.
  Se permite una lectura del MSR 1Bh tras las comprobaciones de CPU.
  Se validan el prestamo de framebuffer y los rangos ACPI antes de usarlos.
  Cada dibujo escribe 688128 B de pantalla. Dos dibujos en el caso normal.
- El proceso QEMU acumulo 8.7031 s de CPU hasta la muestra normal con
  firmware y menu. Sin medida de vatios, grados o CPU del kernel en placa.

Desde la raiz usar `python -B -m tools survey_bench` para repetir los
arranques virtuales o `python -B -m tools survey_bench --review` para
cotejar el contrato y el informe sin arrancar QEMU. El banco solo crea
una ESP local en build/host. No modifica el volumen de prueba.

Para comparar el volumen preparado con los tres archivos de BSP 01,
ejecutar `python -B -m tools survey_bench --review --media A:/`. Si se
omite `--review`, el banco compara los archivos antes y despues de los
13 arranques de QEMU. La prueba virtual usa copias en build/host.
No montar el volumen fisico como disco de QEMU. Si falla una huella,
detener la prueba y revisar el archivo que indica el banco.

Usar la entrada exacta `BMO-X2_R` que apunta a
`\EFI\BMO-X2\BOOTX64.EFI`. Las entradas antiguas de BMO-X2 y RTX
pertenecen a otros perfiles. No copiar amd_pair ni sus controles a la
particion de arranque. La fase 09 con hoja 8000001E confirma la lectura
del BSP y deja pendiente el alta de los otros once procesadores.
