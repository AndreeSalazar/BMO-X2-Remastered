# Proteccion del CORE de Ring 0

[Guardianes](../GUARDIANES.md) | [Presupuesto 0.2](PRESUPUESTO-02.md) | [Informe Q35](../../Reports/core-guard.json)

## Que se protege

El driver xHCI y el lector de Ring 3 comparten una raiz de traduccion
con el supervisor durante su turno. Ninguno debe poder escribir el codigo
del supervisor. Las CPU tampoco deben encontrar un segundo mapeo escribible
de ese codigo. Al retirar el dominio, sus hojas de usuario y DMA deben
desaparecer antes de reutilizar la memoria.

El servicio de entrada consume las dos cargas RX ya existentes. El control
nuevo se ejecuta en el anfitrion. El coste adicional en Ring 0 es 0 B de
codigo y 0 B de datos. Los perfiles del [plan](PRESUPUESTO-02.md)
conservan sus limites. No se habilita DMA fisico.

## Candado de compilacion

[core_lock.py](../../tools/core/core_lock.py) guarda ocho referencias SHA-256
independientes del [manifiesto](../../kernel/manifest.json) y de los
informes. Las referencias corresponden a las imagenes base de 0d50a59.

| Ruta | Perfiles | Rechazo |
|---|---|---|
| [Verificador general](../../tools/verify.py) | entry | Falta la entrada, cambia el tipo o difiere el ELF completo |
| [Enlace de entrada](../../tools/input/input_contract.py) | input_pair, input_bridge, unified, parked, usb11, usb12, usb13 | El ELF final no corresponde al perfil pedido al ensamblar |
| Verificacion del manifiesto | Los ocho anteriores | Se cambia o se retira una huella registrada |

El candado cubre cabeceras, cargas, tablas iniciales y clientes incluidos
en cada ELF base. Se conservan Capstone, las restricciones de escritura,
los controles de destino y el [contrato ABI de unified](../../tools/services/abi_lock.py).
La [sonda 15](../Metal/SONDA-15.md) agrega una novena referencia separada
para el inventario y la retirada en un arranque Q35. Se cotejan el ELF y
el manifiesto. Se prueban veinte cambios de modulo en HOST.
La [sonda 16](../Metal/SONDA-16.md) tiene la decima referencia. Elimina
la reapertura y revoca el canal antes de esperar los acuses, incluso
cuando el segundo inventario falla o queda bloqueado.
Los escritorios, otras sondas y los ELF alterados por los bancos tienen
contratos separados. Las variantes negativas se crean despues de comprobar
la imagen base y se identifican por su propia huella.

Un fallo obliga a comparar ambos ELF y localizar los modulos afectados.
Si el cambio es deliberado, revisar primero la necesidad, las cuotas, la
ABI y los casos negativos. Preferir un perfil experimental separado
mientras se mantiene la referencia anterior. Ningun comando de registro
del proyecto actualiza las referencias del candado.

## Comprobacion en ejecucion

El [banco del CORE](../../tools/core/core_guard.py) reconstruye usb13 dos
veces y verifica el contrato enlazado. QEMU usa Q35 con doce CPU virtuales.
El modelo avisa de una limitacion de SMT. Las identidades APIC se cotejan
por QMP y no acreditan equivalencia de rendimiento con el Ryzen.

| Arranque | Evidencia observada |
|---|---|
| active | ELF base en WAIT. Los doce hilos comparten raiz y la mascara de entrada es 0FFFh. |
| usb_b | El mismo ELF rechaza las funciones 0, 1, 3 y 4 del grupo virtual sin escribir la configuracion PCI tras la entrada. |
| reader_dma | Se altera solo el lector de Ring 3. Doce acuses y cierre 1FFFh. Tablas de usuario y DMA vacias. |
| lost_one | La ausencia del AP 11 deja 07FFh. Se bloquea la reutilizacion. |
| stale_ack | Un acuse previo deja 0002h. Se rechaza el cierre. |

En active y reader_dma se detienen las CPU para tomar muestras separadas.
Se cotejan CR0.WP, paginacion, CR3, CR4 y EFER.NXE en cada CPU. El banco
lee por direccion fisica los 4094 B criticos y 4077 B auxiliares y compara
sus huellas con las cargas del ELF base. Verifica las siete paginas de
traduccion de CPU, la tabla de E/S y las 36 paginas DTE. Solo se toleran
los bits de acceso y modificacion previstos en las tablas de CPU. Se
rechazan entradas adicionales, alias de escritura y hojas de usuario
sobre el supervisor.

Los 31 controles negativos modifican copias en el anfitrion. Incluyen
un AP con WP o NXE apagado, una pagina de codigo escribible, una pila
ejecutable, una hoja DMA desplazada y un alias tras la baja.

## Retirada con el lector original en un solo arranque

El [banco de retirada](../../tools/core/core_retire.py) usa el ELF base de
usb13 para todo el recorrido. El [informe](../../Reports/core-retire.json)
registra dos muestras de esa misma VM y 52 eventos ordenados. Las huellas
del ELF en la ESP virtual, de los 1032 B del lector en RAM y de las dos
cargas RX coinciden con sus referencias. El diario del lector cambia al
recibir las dos generaciones. Ese estado vive en otra pagina.

1. En WAIT, con teclado y raton activos, comprobar las doce identidades,
   la raiz comun, los permisos y la mascara de entrada 0FFFh. Todavia no
   hay acuses de retirada. El primer marco DMA es el 53.
2. QMP desconecta el teclado virtual. Tras observar el raton solo, conecta
   un teclado USB 1 en el mismo puerto. El [driver](../../ring3/drivers/xhci/rings.rs)
   exige alta velocidad. El error 36h persiste tras los reintentos y el
   driver solicita su salida. Desconectar por si solo no fuerza la baja.
3. El BSP desactiva el bus maestro y obtiene el recibo 64 de AMD-Vi.
   Se coteja su paso por channel_close tras recargar CR3. Cada AP debe
   recorrer remote_ap.flush y remote_ap.ack en ese orden. Solo tras los
   once acuses remotos y el local se acepta remote_close.seal.
   La mascara final 1FFFh incluye el bit de cierre.
4. Los AP se detienen. El BSP reabre una vez con el recibo 96 y el marco
   56. La incompatibilidad persiste y la segunda baja es local. Exigir
   recibo 128, parada KQRZ, handles a cero y tablas de usuario y E/S vacias.
   Las DTE se conservan y el dominio se queda sin hojas DMA.

El ensayo comprueba la primera retirada conjunta y el orden de reapertura
en Q35. Los once AP no ejecutan el driver ni se rearman en esta imagen.
La traza no demuestra que cada CPU tuviera una traduccion previa en su TLB.
Se rechazan 14 controles locales, incluido un ELF truncado frente al candado
independiente. Ninguna copia alterada arranca en este banco. Coste en
Ring 0 de las comprobaciones nuevas, 0 B de codigo y 0 B de datos.

### Entrada general

El perfil [entry](../../Reports/ring0-entry.json) tiene su propio banco.
Los 18 arranques UEFI con TCG dejan en amarillo los vectores 19 (sender_xm)
y 17 (sender_ac). WHPX observa los siete vectores del emisor al repetir
las mismas variantes y cotejar el resultado del receptor. Ambos son QEMU.
Para reproducir los dos recorridos completos usar
`python -B -m tools checkpoint --whpx`.

## Alcance y reproduccion

```powershell
python -B -m tools verify --check-manifest
python -B -m tools core_guard --review
python -B -m tools core_guard
python -B -m tools core_retire --review
python -B -m tools core_retire
python -B -m tools usb15 --review
python -B -m tools usb15
python -B -m tools usb16 --review
python -B -m tools usb16
python -B -m tools phase02
python -B -m tools review_ring0
```

La revision general comprueba los informes guardados. Sin opciones
core_guard ejecuta cinco arranques y core_retire uno con el ELF original.
usb15 ejecuta seis arranques y usb16 diez con sus propias imagenes.
Los volcados quedan en build/host. Solo --record sustituye el informe
correspondiente tras cotejar los resultados.

El candado detecta cambios accidentales siempre que la herramienta y sus
referencias sean de confianza. No es una firma de arranque UEFI. El codigo
que ya ejecuta con privilegio de supervisor conserva la capacidad de
cambiar CR0 y las tablas. Las dos muestras tampoco demuestran proteccion
continua entre observaciones. El estado sigue en QEMU. Quedan pendientes
los [requisitos de integracion en metal](CIERRE-V1.md).
