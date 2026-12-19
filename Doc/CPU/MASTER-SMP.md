# MASTER y SMP en el Ryzen 5 5600X

**Estado QEMU.** El objetivo es comprobar si un coordinador puede admitir
los once procesadores secundarios, distribuir trabajo y detectar una
respuesta incorrecta antes de reutilizar un buzon. El futuro consumidor
es el planificador de servicios. El ensayo no arranca aplicaciones.

## Un kernel y doce ejecutores

El [perfil](../../kernel/cpu/amd/ryzen_5_5600x/README.md) enlaza un solo
ELF x86-64 en NASM. El procesador de arranque (BSP) toma el papel de MASTER.
El hilo 0 del nucleo 0 coordina las rondas sin ejecutar los bloques.
El segundo hilo de ese nucleo puede trabajar en las rondas con SMT.
Los demas ejecutores consumen sus bloques localmente sin volver al BSP
por cada entero. MASTER no es una identidad de usuario ni recibe handles.

El arranque exige doce LAPIC unicos de 0 a 11, BSP 0, AuthenticAMD y
firma 00A20F12h. Cada AP contrasta su descriptor, APIC y topologia
antes de escribir READY. Los pares se validan por CPU. El orden de
la MADT de la placa no es el orden numerico de los LAPIC. La hoja
8000001Eh del Ryzen esta medida [en el anfitrion](AMD-MP.md). TCG avisa
sobre SMT y usa la hoja 0Bh con hipervisor y dos niveles verificados.
El banco comprueba ademas socket, nucleo e hilo por QMP.

## Reparto y registro

| Rondas | Trabajadores | Bloques por trabajador | Motivo |
|---|---|---:|---|
| 1, 4 | LAPIC 2, 4, 6, 8, 10 | 22 | Un hilo por nucleo restante |
| 2, 5, 7 | LAPIC 2 a 11 | 11 | SMT salvo el hermano de MASTER |
| 3, 6, 8 | LAPIC 1 a 11 | 10 | Incluir al hermano de MASTER |

El AP sin trabajo confirma reserva con cuenta y suma a cero.
En modo 10, LAPIC 1 no recibe lotes, pero sigue en espera activa con PAUSE;
este ensayo no lo duerme durante la ronda. Las ocho rondas son una
politica fija de correccion, no afinidad adaptativa. Para comparar
rendimiento quedan pendientes rotar el orden, medir en placa y separar
reposo de espera activa.

Una ronda tiene 110 bloques de 256 enteros. El bloque b empieza en
256*b. Con W trabajadores, el de posicion r procesa r, r+W y asi
hasta el bloque 109. La suma por bloque es 65536*b + 32640. MASTER
verifica por formula la cantidad y suma de cada AP, y despues los
110 bloques y 396478720 de suma total. El banco recorre los enteros
independientemente. Los 880 bloques de un arranque correcto repiten
el mismo conjunto de entrada ocho veces.

Para una maquina mayor se propone un maximo de 32 nucleos fisicos por
dominio, no un limite del hardware ni de hilos logicos. Los dominios
deben seguir la topologia de cache y memoria; varios MASTER locales
deben recibir lotes de un coordinador global. Es diseno: este ELF
solo admite el perfil fijo de 6 nucleos y 12 hilos.

| Offset dentro de la pagina propia | Escritor | Contenido |
|---|---|---|
| 0 | Local | Acuse. Cero inicial, -1 preparado, 1..8 confirmado, -2 fallo local |
| 4..19 | Local | Firma, APIC extendido, nucleo y nodo u origen virtual |
| 20..35 | Local | Suma del ultimo trabajo, RSP de entrada y cantidad |
| 64..67 | Solo BSP | Generacion en los 16 bits altos, W en el octeto medio y posicion en el bajo. FFh indica reserva |
| 128..191 | Local | Ocho pares de suma y cuenta. El BSP guarda los totales aceptados |
| 192..4095 | Local | Espacio restante hasta RSP. Sin escrituras de pila en este ensayo |

La [entrada](../../kernel/cpu/amd/ryzen_5_5600x/bootstrap/boot.asm) publica
el directorio antes de liberar a los AP. El [coordinador](../../kernel/cpu/amd/ryzen_5_5600x/smp/master.inc)
usa una escritura alineada de 64 bits por AP para la entrega y una
de 32 bits para cada orden. El [trabajador](../../kernel/cpu/amd/ryzen_5_5600x/smp/worker.inc)
comprueba la generacion siguiente, el ancho y su posicion. Solo despues
de escribir el resultado publica el acuse. Un buzon conserva la orden
hasta la barrera de los once. Se presupone memoria normal WB y orden de
cargas y escrituras de x86. Este protocolo no se aplica a MMIO ni DMA.

El control de espera usa PAUSE con un limite de 1048576 iteraciones
por barrera y 4194304 por espera de AP. Son cotas de arranque, sin
garantia de tiempo real. Los AP sin bloques tambien esperan con esa
cota. El BSP publica un unico estado terminal en 0xE9. En caso de
error puede quedar trabajo en curso, por lo que no se recicla ninguna
pagina. La parada es HLT con IF a cero. Todas las rutas mantienen
DF a cero, sin llamadas ni retornos. No hay IPI ni despertar posterior.

| Marca | Resultado |
|---|---|
| M | Ocho rondas y todas las comprobaciones completas |
| N | Directorio, BSP o conjunto de LAPIC rechazado |
| C | Identidad o topologia del BSP incompatible |
| T | Falta una respuesta dentro de la cota del BSP |
| D | Un AP rechazo la orden o agoto su espera |
| E | Suma o cuenta incoherente |

## Coste y evidencia

| Modulo | Bytes RX | Caso adverso |
|---|---:|---|
| _start | 218 | Identificador duplicado |
| ap_entry | 356 | Geometria sin SMT |
| release | 49 | Entrega omitida |
| dispatch | 119 | Posicion o hermano SMT incorrectos |
| collect | 211 | Constante incorrecta o suma de AP incorrecta |
| partition | 239 | Salto de generacion o ancho incorrecto |

El total es 1192 B criticos frente a los 1073 B del reparto de dos modos.
Son 119 B adicionales por identificar y comprobar un tercer reparto.
Como `n*W=110` en los tres, el coordinador conserva la formula corta
`(n-1)*W=110-W` sin una multiplicacion adicional por acuse activo.
No se aplica al perfil `amd_local`; su ELF se conserva byte por byte.
Se conservan 56 KiB de datos, 60 KiB de reserva y 8848 B de archivo.
Una pagina para el estado global, una para la pila inicial y doce
paginas de ejecutor. Los registros ocupan los primeros 192 B de cada
pagina incluidos los huecos. Consultar el informe para los tiempos de CPU del proceso QEMU,
incluidos firmware y emulador.
Sin medidas de vatios, temperatura ni ganancia de rendimiento en placa.

Desde la raiz del proyecto ejecutar el [banco](../../tools/amd/master_bench.py).

```powershell
python -B -m tools master_bench --show
python -B -m tools master_bench --review --show
```

La primera orden arranca QEMU. La segunda reconstruye el ELF y coteja
el [registro](../../Reports/amd-master.json). La tabla muestra bloques
por ronda para cada modo. Los totales del BSP son bloques comprobados,
no trabajo de los AP ni ocupacion del Ryzen.

- Verde en QEMU para dos enlaces, 17 mutaciones y 18 casos. Se contrasta
  cada pila, los doce estados HLT y las 96 respuestas por arranque valido.
  La prueba second_width confirma una ronda y rechaza la segunda.
  wrong_total cambia 110 por 109 y debe rechazar la primera ronda.
  wrong_sibling ordena mal la reserva y se rechaza en la primera ronda de 10.
- Amarillo para el rendimiento, la ruta CPUID nativa y la recuperacion.
  El cargador presta paginas y traducciones. No hay guarda ni IDT privada.
- Rojo para reemplazar [la sonda fisica](../Metal/SONDA-BSP.md), iniciar servicios
  SMP o conceder dispositivos. El perfil integrado dispone de cero bytes
  criticos libres. El [siguiente ensayo](SMP-LOCAL.md) mide excepciones,
  TSS, temporizadores y retirada coordinada en un ELF separado.
  [amd_pair](../Ring3/SMP-RUST.md) prueba dos instancias en CPL3 sin USB ni DMA.
  El [plan de rendimiento](MASTER-RENDIMIENTO.md) separa el trabajo
  util de la ocupacion y fija las comparaciones de SMT y latencia.
  Ver [CPU y GPU](CPU-GPU.md).
