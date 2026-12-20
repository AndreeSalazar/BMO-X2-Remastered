# Sonda 06. Retirada local de una pagina prestada

Decision previa para 0.2. El gestor de servicios de Ring 3 necesita evitar
reutilizar memoria antes de que cada CPU deje de traducir la direccion.
El BSP es el unico propietario de la hoja. Sin entrega a clientes, PCI,
DMA, reset, IPI ni IRQ habilitadas. Perfil independiente de ensayo.
Limite 4096 B RX y 57344 B RW. Propuesta de 12 paginas de datos.
Prueba positiva: los doce LAPIC leen la pagina, recargan CR3 y confirman
un fallo de pagina al repetir la lectura. Si se conserva la hoja o falta
un participante no se admite el cierre. No reutilizar la pagina.

## Metal verificado en un arranque

[Foto original](../../Reports/metal-377bee4.png) e
[informe](../../Reports/metal-377bee4.json) del Ryzen 5 5600X con la
revision 377bee4. El propietario obtuvo fase 9 en la hoja AMD 8000001E.
Los doce hilos estaban listos. Los doce confirmaron la retirada en una
ronda con mascara FFF y error cero. Tras el arranque se cotejaron el
cargador, el menu y los tres ELF seleccionables del volumen BMO-X2.
El inventario MADT y CPUID del host coincide con el registrado.

Para revisar la transcripcion y la identidad de la foto y del ELF usar
`python -B -m tools topology_gate --review`. El panel acredita el
resultado del ensayo de CPU. Los volcados y trazas son del banco QEMU.
USB B queda fuera de esta medicion.

## Resultado y alcance

[Informe](../../Reports/ryzen-retire.json) y [panel QEMU](../../Reports/ryzen-retire.png).
Entrada de 187 B. Los 3404 B RX cuentan como criticos. Quedan 692 B
hasta 4096. De 57344 B RW se usan 49152 B, una pagina de estado, seis
para doce puestos de 2048 B, una prestada y cuatro de tablas.

Tras doce lecturas del testigo 600D, el BSP borra la hoja mediante XCHG.
Cada CPU recarga CR3 y repite la lectura. Solo cuenta el fallo de pagina
de supervisor con error cero, CR2, RIP, CS y estado local esperados. Se
comprueba la mascara completa, el contador y los doce puestos. Los AP
quedan detenidos. El BSP recupera la raiz del cargador para dibujar.
La retirada se limita a la raiz de prueba. Pueden existir otros alias.

El banco contrasta marcos IST, tablas, RAM, panel y trazas. Comprueba
25 mutaciones del ELF y 23 casos QEMU. Con la hoja presente o marco
incorrecto exige error 50 y cero acuses. Con estado obsoleto rechaza
incluso una mascara completa. Sin mascara exige error 60. TCG usa la hoja
B y advierte sobre SMT. La copia de control AMD nunca se instala.

## Reproduccion y ensayo en placa

Desde la raiz del proyecto, el primer comando coteja el informe, el
segundo repite el banco y el tercero ensaya el menu en build/host.
El ultimo solo lee el volumen seleccionado.

    python -B -m tools retire_bench --review
    python -B -m tools retire_bench
    python -B -m tools retire_menu
    python -B -m tools retire_menu --media A:/

Conservar PAUSE, REPOSO, el cargador y entry.elf. La tercera opcion usa
EFI/BMO-X2/retire06.elf. Antes de cambiar el menu identificar el volumen
BMO-X2, respaldar y cotejar la configuracion anterior. Para volver al menu
dual restaurar solo limine.conf del respaldo verificado. El ELF 06 quedara
sin seleccionar. Reservar la configuracion individual de dos segundos para QEMU.

En el Ryzen 5 5600X con SMT activo entrar por la opcion UEFI habitual de
BMO. Si falta el menu de tres opciones, detener la prueba. Elegir 3 con
dos pulsaciones abajo y Enter. Fotografiar todo el panel antes de reiniciar
manualmente. El final detenido es intencional. Exigir estas filas en hex.

    FASE HOJA   00000009 8000001E
    MP LISTOS   00000FFF 00000FFF
    FASE ACUSE  00000001 0000000C
    BAJA ERROR  00000FFF 00000000
    FIN / 12 BAJAS VERIFICADAS

Una parada, pantalla vacia o diferencia deja el ensayo pendiente.
Volver a cotejar el medio tras el arranque y guardar la foto con la
revision. El semaforo integrado 0.2 sigue rojo. Falta demostrar retirada
con servicios activos y aislamiento del grupo USB B en el mismo perfil.
