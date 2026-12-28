# Guardianes de Ring 0

El [candado del CORE](Arquitectura/CORE.md) fija ocho imagenes de partida
y las sondas [15](Metal/SONDA-15.md) y [16](Metal/SONDA-16.md).
Los bancos de usb13, usb15 y usb16 comprueban
en Q35 los permisos durante WAIT y tras la retirada.

Aplicar [Rule-RING0](Rule-RING0.md) a toda imagen. Los controles nuevos de
escritura cubren los tramos enumerados de amd_resident y ryzen_recovery. El resto conserva
su contrato anterior. Esta politica no dicta la estructura interna de Rust.

## Antes de tocar una ruta critica

1. Declarar consumidor, dueno, recurso prestado, vida del prestamo y caso
   adverso. Anotar que arrastra el cambio, que se pierde si falla y cuanto
   consume. Separar el riesgo del cambio del [resultado observado](SEMAFOROS.md).
2. Dar a cada objeto una region, alineacion, ancho y escritor por fase.
   No aceptar un puntero de usuario como destino supervisor. Sin permiso
   explicito no se escribe. Solo el par puede publicar o cancelar en EVENT
   remoto, con operacion atomica. La lectura previa no concede exclusividad.
3. Acotar el tamano antes de sumar, multiplicar o desplazar. No permitir
   que una generacion alcance el espacio del handle de cierre. Preservar
   la cuota de llamadas y el plazo al esperar, despertar o reintentar.
4. Tratar la entrega como un prestamo por generacion. Antes de reciclar,
   retirar permisos, desmontar hojas, confirmar las doce recargas, borrar
   y comprobar antes de volver a mapear. Si falta un acuse, conservar la
   reserva inaccesible. Nunca reciclar confiando solo en un temporizador.
5. Separar la autoridad del proceso de la del hilo. ARMED puede seguir
   activo mientras el hilo espera la barrera en HLT. El BSP exige la baja
   del proceso y sus tokens. No apagar el temporizador del otro ejecutor.
6. No ampliar memoria en respuesta a una falta. En este perfil la reserva
   es fija y no hay heap. Un #PF de usuario retira al titular desde IST.
   Un fallo supervisor, un destino desconocido o una tabla incoherente
   bloquean la ruta. No habilitar recuperacion generica de #PF ni vender
   el control de reserva como solucion de agotamiento global de memoria.
7. Prohibir macros con efectos ocultos sobre IF, DF, CR3, MSR, pila,
   destinos o permisos. Declarar entradas y registros destruidos. Sin
   macros que acepten instrucciones libres ni excepciones por identidad.
8. Verificar el ELF final independientemente de la fuente. Un cambio de
   huella exige revisar la causa y repetir los casos. No regenerar huellas
   como sustituto de la inspeccion de instrucciones.

## Controles ejecutables de amd_resident

| Momento | Barrera | Prueba de rechazo |
|---|---|---|
| Ensamblado | [NASM](../kernel/guards/resident.inc) comprueba cuotas, 23 paginas, historial, FX, celdas y alineacion | 13 hilos, cuota 801, historial sobre IRQ |
| Limpieza | clear_worker acepta solo offset y ancho registrados. clear_lease cubre [112,156). wipe_owned acepta tres tramos | TOKEN, ancho de ACK, offset no alineado, RELOADED, pila larga, celda extra y destino libre |
| Enlace | [Segmentos](../kernel/cpu/amd/ryzen_5_5600x/pair/boot.ld) con RX separadas, usuario y pilas fijos | Una pagina sobrante en datos o pilas |
| Binario | [Capstone](../tools/amd/resident_guard.py) comprueba destinos RIP, operandos y orden de escritura del IPC, copia y borrado del BSP. El examen de baja debe ser de solo lectura | Desplazar una escritura, alterar las longitudes de REP o el paso de puesto |
| Ejecucion | [Banco](../tools/amd/resident_bench.py) contrasta PTE, CR3, registros, cuotas y prueba de Rust | Acuse viejo, baja durante WAIT, handle caduco y fallo de pagina |

En la limpieza IF=0 y DF=0. El BSP es el unico escritor. RBX apunta al
puesto retirado, EAX y RAX son cero. clear_worker conserva registros.
clear_lease y wipe_owned consumen RCX y avanzan RDI. No usan pila ni
reservan memoria. Dos pilas suman 1024 palabras de 8 B y cada buzon
ocupa cuatro. El historial guarda 128 B por puesto dentro del BSP.

El control de operandos incluye LOCK aunque el desensamblador no marque
CMPXCHG como escritura. El [contrato comun](../tools/amd/pair_contract.py)
tambien coteja destinos, hojas, MSR, HLT, IRETQ y pila Rust. La combinacion
detecta cambios en las rutas medidas. No demuestra ausencia universal de
comportamiento indefinido, carreras o fallos de hardware.

En [SONDA 05](Metal/SONDA-05.md) comprobar ademas la seleccion explicita
de placa y el contador de IPI en offset 84. El campo de WAIT guarda una
duracion en RSI, distinta del instante absoluto de Q35. La limpieza
incluye RETRIES sin invadir SAMPLED. Dos casos negativos adicionales
quitan la seleccion o desplazan el contador. Prohibir recuperar #PF.

## Alcance y coste

El banco se reproduce con `python -B -m tools resident_bench`. La opcion
`--review` reconstruye el ELF dos veces y comprueba el informe local.
Los diez rechazos NASM se prueban sobre copias de trabajo. Las guardas
de preprocesador y la inspeccion de host no reservan RAM del destino.
Las instrucciones expandidas ya cuentan en el modulo que las ejecuta.
Ver [coste por modulo](Ring3/RESIDENTE.md) y [reglas de consumo](SEMAFOROS.md).
