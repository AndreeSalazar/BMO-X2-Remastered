# Topologia 0.2. Doce procesadores y rama USB B

El [banco](../../tools/amd/topology_gate.py) cruza las identidades del host
con la sonda IPI 03 y arranca dos ELF distintos en Q35. Cubre el rechazo
temprano de entradas incompatibles. Los [seis requisitos de cierre](CIERRE-V1.md)
siguen abiertos. Ningun dispositivo fisico se asigna a la maquina virtual.

## Que se mide

La lectura actual compara MADT y dos pasadas de CPUID por afinidad con
[amd-mp](../../Reports/amd-mp.json). El orden MADT es 0,2,4,6,8,10,1,3,5,7,9,11.
Se compara el conjunto de ID con la mascara 0xfff, el BSP 0 y las respuestas
0xffe de la [sonda IPI](../../Reports/metal-ff64e32.json). El orden de
enumeracion no determina el BSP.

En QEMU se consulta apic-id de cada CPU mediante QOM y se verifica el mapa
de seis nucleos con dos hilos por nucleo. Un indice de CPU correcto con un
APIC duplicado invalida el resultado. QEMU 11.1 advierte de una limitacion
de SMT en el modelo usado. No inferir escalado ni equivalencia de CPUID.

La rama real contiene un puente y cuatro funciones en el bus 2b. La
[sonda USB B](../../Reports/metal-e007276.json) registra cinco miembros
sin prueba de aislamiento y dos con bus master heredado. Q35 reproduce
los numeros de funcion en otro bus con dispositivos de prueba.

| Funciones observadas en Q35 | unified | parked |
|---|---|---|
| 0,1,3,4 | KA! | KP! |
| 0,1,3 | KA! | KP! |
| 0,1,3,4,5 | KA! | KP! |

**Verde en QEMU para estos rechazos.** unified para en la topologia de
CPU antes de evaluar PCI. parked supera esa etapa y rechaza el grupo PCI.
Se exige BSP detenido en CPL0 y, en parked, once AP en reposo al tomar la
muestra. La traza debe contener el reinicio de IOTLB y carecer de escrituras
MMIO AMD-Vi, invalidaciones, resultados de traduccion y fallos de pagina
AMD-Vi. Una traza vacia invalida el caso.

**Rojo para la integracion fisica.** Una muestra en reposo no demuestra
retirada de traducciones por CPU. El siguiente paso es identificar en el
mismo ELF las CPU que usaron el dominio y exigir acuse de cada una antes
de reutilizar memoria. Probar el caso de acuse ausente. Para USB B falta
demostrar aislamiento o exclusividad de toda la rama. Mantener bloqueados
DMA y reset en la placa.

## Reproduccion

```powershell
python -B -m unittest tools.amd.test_topology_gate
python -B -m tools topology_gate --review
python -B -m tools topology_gate
```

La revision reconstruye ambos ELF y coteja el [informe](../../Reports/topology-gate.json)
con las referencias guardadas. La ejecucion completa requiere el host de
referencia y hace seis arranques. Solo --record actualiza el informe tras
validar los seis casos. La revision general incluye --review. Coste en
Ring 0 de estos controles de host, 0 bytes de codigo y datos.

## Retirada de memoria

El [banco local](../../tools/amd/retirement.py) ejecuta cuatro variantes
de fallo de cada perfil, con las huellas de los bancos originales.
La traza de bloques TCG cubre los 8192 bytes virtuales del codigo supervisor.
Se contrasta con el ELF enlazado el destino del borrado de nueve entradas
y la secuencia de lectura y recarga de CR3. Se comprueba la parada posterior,
PCID desactivado, la pagina de tablas de cliente y la pagina de traduccion
de E/S vacias y la ausencia de handles. En parked los once AP muestreados
tienen otra raiz y conservan RIP, RSP y CR3 entre muestras.

Los [ocho resultados](../../Reports/retirement.json) solo demuestran el
camino terminal local del BSP en estos casos. La variante no_receipt
corresponde al recibo de DMA. No equivale al acuse de otro LAPIC. La traza
no mide directamente una TLB fisica ni demuestra ausencia de accesos fuera
del intervalo observado.

La [sonda 05](../Metal/SONDA-05.md) tiene otro ELF y carece de USB y DMA.
El [banco de acuses](../../tools/amd/flush_audit.py) extrae de RAM la
generacion de cada LAPIC, el lanzamiento y la epoca, incluso al bloquearse.
Estos son los [resultados de QEMU](../../Reports/flush-audit.json).

| Caso | RAM observada | Resultado |
|---|---|---|
| missing_flush | Solo 0, 2 y 4 confirman generacion 1 | Epoca 0, sin segunda sesion |
| stale_flush | BSP en 2 y once AP en 1 | Segunda sesion iniciada, cierre final bloqueado |
| normal | Doce acuses de generacion 2 | Cierre aceptado |

## USB B y decision de arranque

El inventario del [Ryzen](../../Reports/ryzen-host.json) contiene en la misma
rama el puente 00:08.1 y las funciones 2b:00.0, .1, .3 y .4. Entre ellas hay
un controlador USB y una funcion de audio. El inventario de Windows por si
solo no acredita ACS, drenaje ni control exclusivo. El banco de
[cuarentena](../../Reports/quarantine.json) solo admite su laboratorio Q35.
Los cuatro casos adicionales cambian .1 o .4 por .2, agregan .7 o dejan
solo .0 y .3. Los cuatro exigen parada en fase 7 sin escrituras de
configuracion tras el inventario, reset ni traducciones AMD-Vi.

```powershell
python -B -m tools retirement
python -B -m tools flush_audit
python -B -m tools quarantine_bench
python -B -m tools review_ring0
python -B -m tools metal_status --media A:/
```

El ultimo comando lee el directorio EFI/BMO-X2 del volumen indicado y
muestra el estado registrado. No inspecciona el orden de arranque UEFI.
Devuelve 2 porque no existe un instalador verificado del candidato 0.2.
El menu PAUSE / REPOSO selecciona archivos de EFI/BMO-TEST. Reemplazar
solo entry.elf no cambia lo que arranca ese menu.

## Retirada sin dispositivos completada en metal

La [sonda 06](../Metal/SONDA-06.md) obtuvo doce acuses en la raiz temporal
del Ryzen. El menu ofrece la prueba como tercera opcion manual. La revision
cruza la foto y el medio con las doce identidades. Las mascaras de la sonda
03 y la 06 son distintas porque solo la segunda incluye al BSP en el acuse.

## Ensayo 07 de la etapa 0.2

La [sonda 07](../Metal/SONDA-07.md) mide la retirada y compara dos veces
el puente y sus funciones sin cambiar PCI. La ventana se cierra antes
del panel. El perfil carece de permisos incluso con muestras iguales.
La denegacion por BMO no detiene un bus master heredado del firmware.

Para cerrar 0.2 se necesita demostrar aislamiento o control exclusivo
del grupo en el mismo perfil. El [ensayo 07](../../Reports/metal-65b8eb4.json)
confirma ACS incompleto en los cinco miembros y BME heredado en dos.
Mantener el grupo indivisible. Verificar propiedad y ausencia de actividad
pendiente de todos sus miembros antes de estudiar una entrega. Una
funcion ajena, un permiso heredado o una lectura desconocida bloquean
la entrega. No llevar FENCE a la placa.

### Coste antes de integrar

El [manifiesto](../../kernel/manifest.json) mide 3404 B criticos y 49152 B
RW en ryzen_retire. Con ese reparto quedan 692 B criticos y 8192 B RW.
El perfil separado usb_b declara 4516 B de codigo, 3803 B criticos y
180224 B RW. Solo su modulo branch ocupa 929 B. El perfil completo supera
por si solo la cuota actual de 57344 B RW. No trasladar sus reservas.
Medir primero las ventanas de lectura y el estado minimo de los cinco
miembros. Separar el coste critico de los recorridos de inventario segun
Rule-RING0 y medir el ELF enlazado antes de decidir su viabilidad.

## Ensayo 08 y reserva del grupo

La [sonda 08](../Metal/SONDA-08.md) conserva el inventario y la retirada
de 07. Sustituye la medicion ACS por Command y Device Status. El filtro
sigue denegando la rama completa. No combinar dos arranques para afirmar
que se observaron todos los estados a la vez. El cierre activo se ensaya
solo en el perfil virtual quarantine. La propiedad fisica sigue pendiente.

## Retirada con el servicio de entrada

La [sonda 16](../Metal/SONDA-16.md) borra el canal y las hojas antes de
pedir los acuses. Detecta en Q35 la perdida del bit de entrada del AP 11,
un acuse previo y dos cambios en la rama B. El controlador usado por el
driver esta fuera de la rama observada. El [informe de alcance](../../Reports/phase02.json)
separa este ensayo de las muestras de placa y de las rutas del anfitrion.

En el Ryzen, el puerto 00:08.1 y el controlador 2B:00.3 conservan BME
en la muestra 14. Las cuatro rutas INTx de GP13 son candidatas. No
seleccionar una por el numero de funcion. El proximo candidato de placa
debe cotejar en un solo arranque las identidades, la ruta, la retirada
por CPU y las condiciones de propiedad de los cinco miembros. Si ACS
sigue incompleto y no se acredita exclusividad, denegar la entrega.
No instalar el ELF Q35 ni habilitar DMA fisico para hacer esta prueba.

La [politica de grupo Rust](GRUPO-PCI-02.md) distingue el xHCI de la
funcion de seguridad y el audio; deniega la rama compartida, bloquea
el reset y conserva los doce requisitos de identidad y acuse.
