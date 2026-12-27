# Linea de llegada de Ring 0

La version del proyecto empieza en **0.1**. La meta **1.0** congela el
perfil AMD de referencia, su ABI y su evidencia. Los numeros de version
del producto, de un contrato de driver y de un paquete no se negocian
entre si. Ni una etiqueta Git ni un informe QEMU promueven a metal.

## Corte 0.1 reproducible

El candidato [unified](UNIFICADO.md) usa un BSP Q35, un puerto PCIe,
xHCI, AMD-Vi e INTx. [El verificador](../../tools/closure.py) vuelve a
enlazar dos veces, comprueba la imagen, la puerta y sus dependencias,
revisa los 73 casos y las dos capturas de [QEMU](../../Reports/unified.json)
y contrasta el [contrato de entrada](../Dispositivos/DRIVERS-RING3.md)
con el driver enlazado. La variante parked y el escritorio son perfiles
separados. No sumar sus coberturas para dar por aprobado un solo ELF.

| Partida | Coste en unified | Limite o motivo |
|---|---:|---|
| NASM RX | 8164 B | 8192 B, quedan 28 B |
| Subconjunto critico ya incluido | 4090 B | 4096 B, quedan 6 B |
| Datos del supervisor | 68 KiB | Excepcion Q35 con puente, incluidas 4 paginas DTE |
| Cliente xHCI y gestor | 6440 y 2208 B | Huellas independientes del kernel |
| Reserva total ELF en RAM | 120 KiB | 30 paginas, sin contar firmware ni MMIO |
| Cambio de la puerta por los contratos | 0 B | Igualdad de los ELF en cuatro perfiles |

Verde en QEMU para este perfil. Amarillo para latencia, CPU y extrapolacion
a carga real. El [registro](../../Reports/unified.json) separa tiempo de
CPU del proceso QEMU, tiempo de pared y ciclos de prueba. No deducir
vatios, temperatura, FPS ni autonomia. El HOST y los tests se ejecutan
fuera del invitado.

## Frontera protegida en 0.1

La referencia independiente del manifiesto cubre el codigo de unified en
Q35. El [control](../../tools/services/abi_lock.py) prueba 13 alteraciones,
incluidas las dos entradas de cliente y los ocho operandos derivados.
Los bytes del limite RX y los destinos PCI dependen del tamano del cliente.
Se comprueban antes de compararlos con la referencia. Los hashes completos
de cada ELF siguen siendo obligatorios. No sustituir la referencia para
hacer pasar una regresion. Separar un nuevo perfil si cambia el mecanismo.

La [prueba de escritorios](../Ring3/NAVEGACION.md) cambia el consumidor
en Rust sin ampliar la puerta. La politica de teclas queda fuera de NASM.
El perfil de doce hilos parked y la salida grafica conservan sus propios
contratos. Esta comprobacion no acredita compatibilidad con cualquier driver.

## Criterios de salida hacia 1.0

Los cortes siguientes son metas de trabajo. Cada fila establece una
prueba que puede fallar. La [regla 5](../Rule-RING0.md#5-criterio-de-congelado)
sigue siendo obligatoria para autoridad, plazos, contextos e identidad.

| Corte propuesto | Bloqueo de cierre | Evidencia que permitiria retirarlo |
|---|---|---|
| 0.2 | madt_single_bsp | Admitir los 12 procesadores reales en la misma imagen. Documentar ejecutores y reposo, comprobar identidad y retirada de traducciones en cada CPU que haya usado el dominio. Rechazar duplicados. |
| 0.2 | pci_group | Identificar USB B y todas las funciones, puentes, alias y rutas que puedan alcanzar el grupo. Demostrar aislamiento efectivo o una concesion exclusiva del grupo completo. Denegar ramas compartidas sin prueba. |
| 0.3 | rid_and_dte | Cubrir los RID requeridos por IVRS y el inventario, con todas las demas entradas denegadas. Comprobar tablas y coste antes de habilitar DMA. |
| 0.3 | dma_and_drain | Registrar transferencia al unico buffer autorizado, rechazo fuera del dominio, baja con PCI sin bus master, drenaje, invalidacion y recibo vigente. Bloquear reapertura con actividad pendiente o recibo ausente. |
| 0.4 | irq_delivery | Observar fuente fisica, entrega, acuse, mascara y retorno a WAIT. Diferenciar despertar por reloj. Verificar silencio tras la baja y reanudacion sin perder eventos. |
| 1.0 | integrated_metal_cases | Misma imagen en el Ryzen con teclado, raton, retirada, desconexion, reinicio y rechazo de handles anteriores. Conservar resultados identificables por caso y repetir desde arranque frio. |

**Rojo hoy para metal integrado.** El [informe](../../Reports/closure.json)
conserva seis bloqueos. La reserva de tablas observada en la sonda Ryzen
es 144 KiB. Sustituir los 16 KiB de tablas Q35 proyecta 196 KiB de datos
de supervisor, antes de otros costes. Esa cuenta no autoriza reservarlos.
La [sonda 05](../Metal/SONDA-05.md) debe verificarse aparte y no cierra
por si misma ningun requisito de DMA.
La [sonda 19](../Metal/SONDA-19.md) acredita ahora en un arranque fisico
una reserva de 2 MiB de Limine y las 65536 entradas de denegacion,
fuera del CORE. No se programo AMD-Vi, ni se comprobo la propiedad
del grupo o el drenaje. Por ser una imagen separada, no elimina el
bloqueo rid_and_dte del candidato integrado.

## Meta-Kernel: identidad de la evidencia

El juez vive en `tools/closure.py` y cuesta 0 B al kernel. Un resultado QEMU
solo cubre el perfil y el ELF del manifiesto. El control auxiliar parked
y la Sonda 05 siguen siendo utiles, pero no sustituyen al candidato.
Cambiar a mano la marca de estado o de congelacion tampoco aporta evidencia.
Hasta disponer del verificador de metal, el cierre conserva los seis
requisitos abiertos, aunque un diagnostico auxiliar mejore.

`python -B -m tools closure --self-test` ejecuta los controles de alcance
sin enlazar ni arrancar QEMU. No sustituye la revision completa ni
`python -B -m tools closure --require-frozen`.

## Decision y mantenimiento

1. Antes de modificar un mecanismo, registrar consumidor, operacion,
   cuota, fallo que se evita, coste anterior y posterior y control negativo.
   Requerir decision del propietario para crecer. Sin root ni atajos.
2. Reproducir el [checkpoint](../../tools/checkpoint.py) y la revision
   global. Conservar resultados por acelerador, versiones de herramientas,
   hashes de fuentes, driver, NASM, ELF, cargador y configuracion.
3. Para cerrar 1.0 revisar por separado el registro de metal del candidato,
   los casos adversos, commit y limites. El evaluador actual solo reconoce
   0.1. No acepta cargar una marca manual de congelacion. Hace falta
   incorporar un verificador de esa evidencia antes de promover el perfil.
4. Tras el cierre, cualquier cambio de la frontera privilegiada reabre
   las pruebas afectadas. Un driver nuevo que encaje en los mecanismos
   existentes debe conservar el codigo NASM y aportar contrato y pruebas.
   Una operacion incompatible exige otra version de ABI.

El soporte general de paquetes, el [Desktop](../Ring3/ESCRITORIO-QEMU.md),
DOOM, VERRANO y PROTON-X no son criterios de congelacion. Un primer juego
necesita servicios de usuario y su propio banco de integracion.
