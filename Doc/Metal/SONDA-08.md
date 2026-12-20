# Sonda 08. Condiciones de control del grupo USB B

El servicio de entrada necesita que ningun miembro pueda entregarse por
separado. Medir en dos pasadas BME, decodificacion, Transactions Pending y
lecturas desconocidas tras doce acuses. El ensayo conserva la denegacion
de la rama 07. Sin cambios PCI, reset, DMA, IRQ ni entrega al cliente.
Maximo 4096 B RX criticos y 57344 B RW. Rechazar identidad distinta,
cambios entre pasadas y ausencia de acuses. Una muestra limpia tampoco
prueba propiedad ni drenaje. Probar el cierre activo solo en Q35.

## Resultado en metal

[Foto original](../../Reports/metal-f80698e.png) e [informe](../../Reports/metal-f80698e.json)
del Ryzen 5 5600X con la revision f80698e. Se cotejaron los siete archivos
del menu despues del arranque. La fase 9 registra doce acuses sin error y
dos recorridos coincidentes de 257 consultas cada uno.

GRUPO 11B identifica los cinco miembros. CMD 01080108 indica que el
puente 00:08.1 y el xHCI 2B:00.3 conservan bus master y al menos una
forma de decodificacion. IRQP 011B0000 indica que los cinco tienen INTx
sin enmascarar en Command. No se observaron transacciones pendientes ni
miembros con estado desconocido. La medicion no acredita que se haya
entregado una IRQ, que haya trafico DMA ni que se haya drenado la rama.

El resultado valida la denegacion en esta sonda. Para avanzar hay que
establecer como entregar y retirar la rama completa sin permisos heredados
ni propietarios simultaneos. El candidato debe demostrarlo junto a la
retirada por CPU con servicios activos. Otra lectura identica no basta.

## Como probar

En la entrada UEFI habitual de BMO buscar el menu manual. Desde PAUSE
pulsar cuatro veces abajo, verificar la opcion 5 USB B 08 y pulsar Enter.
Si no aparece, no seleccionar otra prueba por su numero. Fotografiar el
panel entero aunque indique parada. Reiniciar manualmente tras la foto.

    FASE HOJA   00000009 8000001E
    MP LISTOS   00000FFF 00000FFF
    FASE ACUSE  00000001 0000000C
    BAJA ERROR  00000FFF 00000000
    GRUPO CMD   0000011B --------
    IRQP DUDA   -------- --------
    VISTOS COD  00000101 00000000
    USB B DENEGADO / SIN DMA
    FIN / 12 BAJAS / USB B BLOQ

Los guiones indican lecturas por recoger. Usar hexadecimal. Cada mascara
asigna el bit 8 al puente 00:08.1 y los bits 0, 1, 3 y 4 a los hijos
2B:00.0, .1, .3 y .4. Leer los dos campos empaquetados por mitades.

| Campo | Cuatro cifras altas | Cuatro cifras bajas |
|---|---|---|
| CMD | IO o memoria habilitada | Bus master habilitado |
| IRQP | INTx sin mascara en Command | Transactions Pending observado |
| DUDA | Reservado | Estado desconocido por funcion |

INTx sin mascara no demuestra entrega de IRQ. DUDA prevalece sobre la
ausencia de bits. Una lectura de Command FFFF, la falta de capacidad
PCIe, un puntero invalido, un recorrido agotado o Device Status FFFF
impiden considerar libre el miembro. La exploracion tiene un limite de
48 capacidades convencionales por funcion. No se inspeccionan MSI/MSI-X
ni se acredita que hayan terminado todas las transacciones.

Se comparan dos pasadas de 257 consultas cada una, tras los doce acuses.
Los codigos 70 a 73 conservan el significado de [07](SONDA-07.md).
Un codigo cero valida la muestra aunque haya actividad o incertidumbre.
La salida mantiene USB B denegado en todos los casos. La sonda 08
sustituye la lectura ACS de 07 para conservar las cuotas. No hereda como
prueba de este arranque las lecturas de 07. Coste de 4077 B RX criticos,
entrada de 187 B incluida, y 49152 B RW. Quedan 19 B criticos y 8192 B RW.

## Alcance del control

El [modelo host](../../tools/amd/group_reservation.py) comprueba reserva
indivisible y baja en dos generaciones, incluidos conflictos, recibos
caducos, estados inciertos y cierres parciales. Su caso positivo presupone
un recibo limpio sintetico. No se emite desde el panel ni llega a Ring 3.
El banco Q35 de cuarentena constata por separado Command 0400 en cinco
miembros y un reset con su traza. No instalar FENCE. Ninguno de estos
ensayos transfiere al Ryzen la propiedad de los dispositivos.

Falta una via verificada de entrega de los cinco miembros sin otro
propietario, con interrupciones y accesos retirados, actividad drenada
y una nueva comprobacion de identidad. Exigir retirada con servicios
activos en el candidato. Mantener cerrada la entrega si falta evidencia.
La regla fisica actual impide modificar PCI y resetear el grupo.

## Reproduccion

    python -B -m tools branch_bench --owner --review
    python -B -m tools branch_bench --owner
    python -B -m tools quarantine_bench
    python -B -m tools retire_menu --owner
    python -B -m tools retire_menu --owner --media A:/

[Informe 08](../../Reports/ryzen-owner.json), [captura Q35](../../Reports/ryzen-owner.png)
y [menu](../../Reports/ryzen-owner-menu.json). La copia normal del banco
solo adapta los datos de placa. El ELF del Ryzen rechaza el MCFG ajeno
en Q35 tras los acuses y antes de recorrer PCI. Solo el ELF del Ryzen
se instala. El ultimo comando verifica los siete archivos tras arrancar.
Para volver al menu de cuatro opciones restaurar solo limine.conf del
respaldo verificado en EFI/BMO-X2 y comprobar con retire_menu --branch
--media A:/. El ELF 08 queda sin seleccionar.
