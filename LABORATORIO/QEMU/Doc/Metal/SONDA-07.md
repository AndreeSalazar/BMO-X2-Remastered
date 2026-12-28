# Sonda 07. Retirada y denegacion de USB B

Decision previa. El servicio de entrada de Ring 3 necesita que el supervisor
rechace un grupo compartido antes de entregar un handle. Medir en el mismo
ELF la retirada de la sonda 06 y el inventario de solo lectura del puente y
sus cuatro funciones. Sin concesion, reset, cambios de PCI ni DMA de BMO.
Reutilizar la PT existente con una ventana UC RO NX temporal. Maximo 4096 B
de codigo critico y 57344 B RW. Si falta un acuse no abrir la ventana.
Si faltan o sobran miembros, o cambia una identidad, rechazar la muestra.

## Resultado en metal

[Foto](../../Reports/metal-65b8eb4.png) e [informe](../../Reports/metal-65b8eb4.json)
de un arranque en el Ryzen 5 5600X de la revision 65b8eb4. Tras el
arranque se cotejaron los seis archivos del menu. Fase 9, hoja 8000001E,
doce acuses y cero errores. Los dos recorridos concordaron. La ultima
pasada conto 101 en hexadecimal, 257 consultas, con codigo cero.

El grupo 11B incluye cinco miembros. BME 108 corresponde al puente
00:08.1 y al xHCI 2B:00.3. El permiso heredado no acredita trafico DMA.
HUECO 11B y ACS 00000003 dejan a los cinco sin aislamiento demostrado.
La sonda mantuvo el grupo denegado. El candidato con servicios activos
sigue pendiente. Revisar con `python -B -m tools topology_gate --review`.

## Limites y criterio

El ELF ryzen_branch ocupa 4065 B RX, todos criticos, y 49152 B RW. La
entrada usa 187 B. El codigo completo cabe en una pagina con 31 B libres.
No usa la reserva de input_bridge ni las tablas privadas de usb_b.

La sonda exige una MCFG unica con suma correcta, cuerpo del Ryzen y sin
solape de la apertura con RAM. Despues de los doce fallos de pagina
esperados y sus acuses, el BSP usa una hoja temporal de supervisor UC
de solo lectura y sin ejecucion. Invalida la pagina al cambiar de funcion
y al cerrarla. Los otros once hilos quedan detenidos. Dos recorridos
acotados comprueban el puente 00:08.1 y las 256 posiciones del bus 2B.
Cada recorrido valida modelos, cabeceras, ventana del puente y clase
xHCI, y limita a 64 las capacidades extendidas por miembro. Compara
mascaras de miembros, bus master, carencias ACS y valor ACS del puerto.

La mascara ACS exige 001D en capacidad y control. Es un filtro. Incluso si
todas las funciones lo cumplen, la sonda deniega el grupo. No cambia BME
heredado, no demuestra drenaje, no programa AMD-Vi y no entrega handles.
No hay prueba de aislamiento frente a DMA de otros agentes.

El verificador del host exige una entrada directa IVHD por RID y rechaza
alias entrantes y salientes, duplicados, omisiones y colisiones con fuentes
especiales. En el inventario actual el alias de FF00..FFFF apunta a 00A5,
fuera del grupo. El pin C sugiere GSI 39 en AR14, pendiente de validar.
El cruce usa el inventario del anfitrion. La sonda no lee rutas de IRQ
ni activa traducciones y el cierre fisico de rutas queda pendiente.

## Arranque manual en el Ryzen 5 5600X

Usar la entrada UEFI habitual de BMO. Con PAUSE seleccionado pulsar tres
veces abajo, comprobar la opcion 4 USB B 07 y pulsar Enter. Si falta la
opcion, detener el ensayo. Fotografiar el panel completo, tambien en
caso de parada, y reiniciar manualmente. La detencion es intencional.

    FASE HOJA   00000009 8000001E
    MP LISTOS   00000FFF 00000FFF
    FASE ACUSE  00000001 0000000C
    BAJA ERROR  00000FFF 00000000
    GRUPO BME   0000011B --------
    HUECO ACS   -------- --------
    VISTOS COD  00000101 00000000
    USB B DENEGADO / SIN DMA
    FIN / 12 BAJAS / USB B BLOQ

Los guiones representan datos por medir. El bit 8 corresponde al puente
y los bits 0, 1, 3 y 4 a los hijos. El ensayo anterior midio BME 108,
huecos 11B y ACS del puerto 00000003. Registrar cualquier cambio.
VISTOS es el contador hexadecimal de la ultima pasada, 257 consultas.
El codigo 70 indica ventana o identidad sin validar, o CPU sin completar.
71 identifica el puente, 72 el recorrido de hijos y 73 la discrepancia
entre muestras. Un fallo previo se localiza por FASE y BAJA ERROR.

## Evidencia y vuelta

[Informe QEMU](../../Reports/ryzen-branch.json), [panel del laboratorio](../../Reports/ryzen-branch.png)
y [menu manual](../../Reports/ryzen-branch-menu.json). La copia de control
adapta solo los datos de placa a Q35. El ELF del Ryzen debe rechazar
Q35 en fase 8 con codigo 70 sin recorrer PCI. El banco verifica la
traza desde la entrada, el mapa final, los marcos, la pantalla y los
controles negativos. Los resultados virtuales no acreditan metal.

    python -B -m tools branch_bench --review
    python -B -m tools branch_bench
    python -B -m tools retire_menu --branch
    python -B -m tools retire_menu --branch --media A:/

El ultimo comando coteja los seis archivos seleccionables o necesarios
en el medio tras el arranque. Guardar la foto y el cotejo antes de marcar
metal. Para volver al menu de tres entradas restaurar solo limine.conf
desde el respaldo verificado de EFI/BMO-X2 y cotejar con retire_menu
sin --branch. El archivo branch07.elf quedara sin seleccionar.
