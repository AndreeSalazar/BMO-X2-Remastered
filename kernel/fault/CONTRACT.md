# Excepciones

Dueno del contrato de marcos y del estado de fallo. `early_faults.inc`
prueba #UD y #GP en CPL0. En #UD la CPU escribe 40 bytes sobre la pila
BSP. En #GP escribe 48 bytes y el primer qword contiene el codigo
de error. Se usa el selector invalido `0x40` para provocar #GP.
Los manejadores usan RAX, RCX y RDX, conservan el marco, publican el RIP
y el codigo antes del vector, emiten `U` o `G` y se detienen en HLT.
QEMU coteja el diario con los marcos y con el sitio de cada sonda.

#PF debe registrar su codigo de error y CR2.
#DF requiere una pila IST propia y TSS. La contencion CPL3 y el retorno
con un marco validado siguen en diseno.
