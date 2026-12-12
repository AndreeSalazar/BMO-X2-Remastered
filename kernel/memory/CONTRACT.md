# Memoria

La pila BSP temprana y la pila IST1 para #PF reservan una pagina cada una,
con limites de enlace disjuntos y observados en QEMU. IST1 usa una entrada
propia en la TSS. Los cortes
siguientes deben acreditar reservas desde el mapa de arranque, sus
disjunciones, tablas propias, NX y vida de prestamos. Las reservas
temporales de Limine conservan su vigencia hasta sustituir sus tablas.
Estado: ambas pilas en QEMU, mapeo propio y paginas de guarda en diseno.
