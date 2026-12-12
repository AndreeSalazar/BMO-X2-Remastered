# Memoria

La pila BSP temprana reserva 4 KiB, alineada a 16, con limites de enlace
observados en QEMU. Su uso actual pertenece a `entry`. Los cortes
siguientes deben acreditar reservas desde el mapa de arranque, sus
disjunciones, tablas propias, NX y vida de prestamos. Las reservas
temporales de Limine conservan su vigencia hasta sustituir sus tablas.
Estado: pila en QEMU, mapeo propio en diseno.
