# Excepciones

Dueno del contrato de marcos y del estado de fallo. `early_ud.inc`
prueba #UD en CPL0 y publica su RIP y vector 6 en el diario inicial.
La CPU escribe el marco de 40 bytes en la pila BSP, sin codigo de error.
El manejador usa RAX, deja el marco intacto, emite `U` y se detiene
en HLT. QEMU coteja diario, RIP de UD2 y marco sobre la pila.

#GP y #PF requieren marcos con codigo de error. #PF debe registrar CR2.
#DF requiere una pila IST propia y TSS. La contencion CPL3 y el retorno
con un marco validado siguen en diseno.
