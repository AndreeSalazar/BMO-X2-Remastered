# Dos servicios Rust en SMP

Estado **qemu** para `amd_pair`. El [servicio](../../ring3/services/pair.rs)
es una plantilla Rust sin biblioteca estandar. Dos instancias arrancan
en CPL3 sobre LAPIC 2 y 4, en nucleos virtuales distintos. El BSP 0
coordina las barreras. Los otros nueve puestos participan en el alta
y la invalidacion. Todo [Ring 0](../../kernel/cpu/amd/ryzen_5_5600x/pair)
se ensambla con NASM. Ningun objeto Rust se enlaza con la RX del nucleo.

## Que se ejecuta

1. Limine entrega doce puestos al arranque comun. El perfil verifica la
   identidad AMD virtual, CPUID, NX, SYSCALL, las bases y las paginas.
   QEMU TCG usa la hoja 0Bh y avisa sobre SMT en el modelo sintetico.
   La prueba contrasta los seis pares de hilos con QMP.
2. Cada CPU prepara GDT, TSS, IDT, IST y reloj. El BSP abre la sesion
   tras doce altas. Se usan xAPIC local y HPET de Q35 como en el
   [ensayo de reloj](../CPU/SMP-LOCAL.md). No se activa un dispositivo USB.
3. Cada ejecutor autorizado tiene LSTAR propia. Antes de escribir en
   SYSCALL cambia a la pila de su puesto. La continuacion unica es
   400005h con RSP 402FA8h. Los selectores de usuario son CS 33h y
   SS 2Bh. Una interrupcion deduce el puesto desde IST3. Los GPR de
   usuario nunca eligen la tabla de derechos.
4. Un turno vencido guarda 15 GPR, los cinco campos del marco y 512 B
   de FX. El supervisor carga FX limpio, duerme un pulso con IF acotado
   y restaura la tarea interrumpida. Comprueba CS, SS, RIP, RSP, flags
   y dominio activo. RF se limpia en el marco de usuario. El perfil
   admite x87, MMX y SSE2, sin OSXSAVE ni migracion.
5. Cada instancia tiene una sesion de 500 ms de HPET comprobada al
   usar la puerta, al revisar WAIT y al reanudar una tarea. El maximo es de 256
   solicitudes por instancia. El vencimiento puede observarse despues
   del plazo, en la comprobacion siguiente. No es tiempo real duro.

## Contrato del canal

Cada una de las dos sesiones mantiene dos extremos durante 64 intercambios
en cada sentido.
Cada uno tiene su propio token de generacion y un permiso independiente
de cierre. Para g entre 0 y 63 el token es base + 10000h + LAPIC + 256*g.
El cierre es base + 20000h + LAPIC. La base vale 0 en la primera pareja
y 40000h en la segunda. Los valores son publicos. La
[puerta](../../kernel/cpu/amd/ryzen_5_5600x/pair/channel.inc) exige el
token completo activo del contexto, su clase, generacion y estado.
El tiempo y la cuota pertenecen a la sesion entera.

| Peticion | Condicion y efecto |
|---|---|
| INVOKE 1 sobre el canal | En fase 0, publicar una palabra de 64 bits y pasar a fase 1. |
| WAIT 0 sobre el canal | Fase 1, RDX cero. RSI de 0 a 25000000 ticks HPET. Cero consulta. Un plazo positivo permite bloquear. Exito entrega 1 y pasa a fase 2. |
| INVOKE 2 sobre el canal | Fase 2 con dato cero. Comprobar sello, leer una vez, retirar el token y avanzar a fase 0 de la siguiente generacion. Tras la lectura 64 queda en fase 3 sin token. |
| INVOKE 3 sobre el permiso de cierre | Aceptar el resultado de Rust solo en fase 3 o al cancelar en fase 4. |

### Por que bastan dos celdas

El [buzon](../../kernel/cpu/amd/ryzen_5_5600x/pair/mailbox.inc) ocupa
32 B en los desplazamientos 480 a 511 de cada pagina emisora entre
IDTR e IDT. Cada celda guarda dato y token del productor. La paridad
de g selecciona la celda local. Un emisor solo avanza despues de leer
la palabra del par. Para escribir g+2 tuvo que leer g+1 y para publicar
g+1 el par tuvo que leer g. Asi, al sobrescribir g ya no quedan lectores.
Esta prueba requiere dos productores fijos, uno por sentido, y una lectura
por envio. No permite escritores adicionales ni envio libre en rafagas.

El modelo del banco recorre 1529 estados alcanzables en el camino normal.
Distingue escritura, publicacion, concesion y lectura por CPU. Comprueba
que g-2 ya fue leida antes de escribir g, que no se desplaza la palabra
concedida y que hay progreso. Tambien encuentra una intercalacion donde
una unica celda sobrescribiria g-1. El modelo supone operaciones ordenadas
y omite fallos y relojes. QEMU prueba esas rutas en el binario.

Los antiguos 8 B de dato local guardan ahora dos contadores de 32 bits,
lecturas completadas y lecturas en las que ya se observo la publicacion
siguiente. El receptor exige en la celda el token del mismo intercambio
con el identificador del otro LAPIC. Un sello incoherente detiene la
imagen antes de leer el dato. Un token caducado de usuario se deniega
sin modificar el buzon ni la generacion actual.

Rust valida cada palabra, incluida la palabra cero de g=1 y todos los
bits a uno en g=2. El resto usa el token XOR 5A5Ah. Acumula cada lectura
con una rotacion de siete bits de la prueba anterior y XOR con el dato.
La semilla es la marca de pila local. El banco reconstruye el resultado
en Python, tambien para el prefijo recibido antes de una baja.
El camino normal usa 192 llamadas utiles, 16 denegaciones deliberadas
y un cierre. La denegacion de permisos antiguos incluye enviar, esperar
y leer. Tambien se prueban un token futuro, uno ajeno, bits altos,
segunda publicacion, cierre prematuro y agotamiento.

### Como se duerme sin perder una publicacion

Los servicios ejecutan un WAIT por mensaje con plazo de 250 ms. Los
otros WAIT de la plantilla prueban argumentos o permisos invalidos.
El dato y el registro viven en RAM WB supervisora. Cada CPU reutiliza
40 B de su pagina en los desplazamientos 64 a 83, 92 a 95, 204 a 211
y 232 a 239. El auxiliar solo lee HPET para decidir el plazo. La
[entrega de la IPI y el reposo](../../kernel/cpu/amd/ryzen_5_5600x/pair/wake.inc)
pertenecen a la pagina critica.

1. El productor escribe dato y sello en memoria WB y publica con LOCK ADD
   de 8 sobre EVENT del receptor. Los bits 3 en adelante cuentan envios.
   El bit 0 se reserva, el bit 1 registra la baja terminal y el 2 una
   espera. LOCK BTS registra WAIT conservando avisos anteriores.
2. El receptor revisa la sesion y la baja. Resta sus lecturas a los
   envios observados. Cero indica espera pendiente, 1 o 2 permiten una
   lectura. Una distancia imposible detiene el perfil. LOCK CMPXCHG
   quita el registro solo si toda la palabra sigue igual. Si cambia,
   volver a decidir sin perder la publicacion ni la baja.
3. Si gana la baja, retirar el canal con -2. Si gana la entrega,
   respetar esa lectura. Al observar la baja en un envio posterior se
   retira el canal. El cierre independiente conserva el prefijo de Rust.
   Sin evento al vencer, retirar solo el registro con LOCK CMPXCHG y
   devolver -4. El usuario puede reintentar WAIT sin repetir el envio.
   El evento visible al revisar precede al plazo relativo. El limite
   de sesion prevalece.
4. Con espera pendiente y plazo vigente, STI, HLT y CLI con R9 de
   usuario guardado en pila local. El emisor solo intenta una IPI fija
   50 al otro LAPIC si ve el registro y el ICR esta libre. Una IPI
   pendiente antes de HLT puede despertar al receptor. El marco IST3
   valida puesto, pila y continuacion. El retorno a la espera limpia IF.
5. La IPI recibe EOI sin consumir turno. Cada despertar vuelve a leer
   EVENT. Los relojes locales y HPET permiten hacerlo incluso sin IPI.
   Se rearma el reloj local solo si se consumio. Ningun despertar
   renueva el plazo ni requiere una nueva llamada de Rust.

## Memoria y retirada

Cada pagina tiene 4096 B. El presupuesto autorizado de **92 KiB** es
exclusivo de este ensayo. Las once tablas ocupan 44 KiB. Siete se
anaden a las cuatro del [perfil anterior](../CPU/SMP-LOCAL.md).

| Paginas del ELF | Propietario y uso |
|---|---|
| 0 | Ring 0 RX critica |
| 1 a 12 | Una pagina por CPU para directorio, tablas locales, registros, FX y pilas |
| 13 a 16 | PML4 A y tres tablas compartidas de la rama alta supervisora |
| 17 a 19 | Rama baja A |
| 20 a 23 | PML4 B y rama baja B |
| 24 | Plantilla Rust de 1166 B, segmento R, mapeado RX en ambas ramas de usuario |
| 25 y 26 | Pilas privadas de Ring 3, RW NX. Alias supervisor para limpieza |
| 27 | Ring 0 RX auxiliar para canal y barreras |

Solo son accesibles en CPL3 la RX en 400000h y una pila en 402000h.
401000h queda ausente. En la raiz A tambien trabajan los puestos que
nunca entran en usuario. La raiz B pertenece a LAPIC 4. Ambas comparten
las tablas altas de supervisor. Sin PCID ni paginas globales. Las dos
paginas MMIO UC NX de xAPIC y HPET no forman parte de la RAM del ELF.

La baja corta los permisos, retira ambas hojas del dominio, recarga CR3
y borra FX, marcos y pilas de entrada del servicio. El BSP espera la
recarga de los doce puestos antes de borrar los dos buzones y las dos
pilas de usuario. En `missing_flush` se suprime el acuse de los puestos
de reserva. Las PTE estan ausentes. Se conservan las dos marcas de
pila y los cuatro pares de palabra y sello en memoria fisica. El cierre queda bloqueado. No hay reciclaje por timeout.
Una NMI en este perfil es terminal. La NMI de retirada de amd_local
no se aplica a marcos de usuario.

### Reapertura tras una baja normal

1. La [barrera](../../kernel/cpu/amd/ryzen_5_5600x/pair/barrier.inc) espera
   los cierres de LAPIC 2 y 4. Solo los dos cierres normales permiten
   la segunda pareja. Los doce puestos deben confirmar la recarga 1.
   Mientras esperan, los AP duermen con el reloj. Una IPI tardia cuando
   el servicio esta retirado y ya confirmo la primera recarga recibe EOI.
2. Tras borrar pilas y celdas, el [BSP](../../kernel/cpu/amd/ryzen_5_5600x/pair/reopen.inc)
   exige fase 3, 64 lecturas, EVENT 512 y cero derechos en ambos puestos.
   Reserva dos registros de 128 B en los desplazamientos 3248 y 3376
   de su propia pagina. El BSP nunca ejecuta CPL3 y no usa ese espacio
   para marcos suspendidos. Guarda resultados, plazos y contadores de
   la primera pareja. Reinicia los campos del canal y las cuotas.
3. Antes del [remapeo](../../kernel/cpu/amd/ryzen_5_5600x/pair/memory.inc)
   las cuatro PTE siguen a cero. El BSP reconstruye la RX compartida y
   las dos pilas RW NX desde la base fisica registrada. Publica la nueva
   base de permisos antes de liberar las dos CPU. Cada una limpia sus
   marcos de reposo y vuelve a entrar por start_service con CR3 propio.
   Rust verifica la marca de pila vacia, el rechazo del canal de la otra
   sesion antes de publicar y el rechazo del cierre ajeno al terminar.
4. Tras ambas salidas, la barrera exige el acuse 2 incluso si se cancelo
   la primera sesion. No se acepta el valor 1 en lugar de 2. Si falta
   un acuse, ni pilas ni celdas se reciclan. No existe tercera sesion.

## Coste y evidencia

| Modulos | Bytes | Motivo |
|---|---:|---|
| Entrada y topologia | 218 + 373 | Directorio, firma y capacidades |
| Mapa y tablas locales | 308 + 526 | Raiz supervisora, GDT e IST |
| Excepciones y reloj | 162 + 959 | Fallos de proceso, IPI, calibracion y rescate |
| Contexto y puerta | 541 + 401 | Preempcion, retorno y revocacion |
| Aviso y bloqueo | 103 | ICR dirigido y HLT con reloj de respaldo |
| Mapa de los servicios | 342 | Ramas bajas y recarga de CR3 |
| Canal y barreras | 504 + 500 | Arbitraje de WAIT y cierre conjunto |
| Reapertura | 238 | Verificar cierre, guardar resultados y renovar la pareja |
| Buzon | 168 | Doble celda, sello y cambio de token |

El control de vector local pendiente suma 31 B sobre los 3902 B
criticos previos. Ahora son 3933 B criticos y 1410 B auxiliares.
Quedan 163 B criticos. La [variante de reparto](MASTER-RUST.md)
cambia el cliente y suma 6 B criticos mas sin reservar otra pagina.
El cliente de prueba del canal usa 1166 B. Su pila usa 80 B contando el retorno
de CALL. El verificador recorre los caminos del cliente, exige la
misma profundidad al unir ramas y comprueba cada llamada a la puerta.
El ELF de 18440 B reserva 112 KiB alineados, con 100 KiB de Ring 0 y
12 KiB de Ring 3. La pila de llamada supervisora usa hasta 40 B al
entrar o retornar a CPL3. El marco de IRQ con GPR ocupa 160 B en IST3.
La espera anidada usa 24 B incluyendo el ajuste de alineacion.

| Caso | HLT en 2 y 4 | IPI en 2 y 4 | Solape 1 en ms | Solape 2 en ms | CPU QEMU en s |
|---|---|---|---:|---:|---:|
| normal | 15 y 17 | 24 y 26 | 5.9787 | 0.6779 | 5.9844 |
| repeat | 18 y 16 | 28 y 30 | 7.1355 | 0.9046 | 6.4375 |
| wait_first | 25 y 27 | 42 y 46 | 5.1203 | 1.1472 | 6.0469 |
| reverse | 25 y 25 | 31 y 37 | 4.2453 | 0.8893 | 6.2656 |
| lost_irq | 22 y 30 | 33 y 34 | 1.6321 | 1.6025 | 5.5156 |
| lost_ipi | 70 y 70 | 0 y 0 | 162.7611 | 153.4961 | 5.8438 |
| lost_both | 43 y 47 | 0 y 0 | 224.6812 | 214.9445 | 5.9375 |
| retired_timer | 26 y 29 | 40 y 45 | 6.3108 | 1.6790 | 6.2969 |

Cada fila registro 209 llamadas por servicio y sesion. HLT e IPI
corresponden a la segunda pareja. En normal LAPIC 2 observo 19 veces
la siguiente publicacion al consumir la actual y LAPIC 4 la observo
21 veces en esa pareja. En mid_fault el receptor confirmo las primeras
32 palabras y cerro por baja. En cancel_race confirmo una y en after_send
la baja precedio a la concesion y confirmo cero.

El solape se calcula con el menor final menos el mayor inicio, segun
el HPET virtual. Incluye suspensiones. El tiempo de proceso incluye
firmware y emulacion. No hay medidas de potencia ni temperatura fisica.

```powershell
python -B -m tools pair_bench
python -B -m tools pair_bench --review
```

El [banco](../../tools/amd/pair_bench.py) enlaza dos veces, contrasta los
[sitios](../../kernel/cpu/amd/ryzen_5_5600x/contracts/pair-sites.json)
y prueba 58 mutaciones de contrato. La primera orden ejecuta 47 casos.
La segunda coteja el [informe](../../Reports/amd-pair.json) y el enlace.
Solo `--record` sustituye la evidencia.

- Verde en QEMU para dos instancias superpuestas, perdida de IRQ local,
  acuse ausente, denegaciones, aislamiento, cancelacion y baja. El
  control `spin` captura las 5632 entradas de paginacion en uso y al
  final. Ambos procesos son desalojados sin hacer mas llamadas.
- Verde en QEMU para WAIT inmediato, bloqueo en ambos sentidos, IPI
  tardia, perdida de IPI con y sin reloj local, consulta, vencimiento,
  exceso de plazo y fallo del par antes y despues de publicar. El
  [control de orden](../../tools/amd/pair_order.asm) usa 27 B en el relleno
  de la pagina critica solo en variantes del banco. Demora el arranque
  de un servicio con el reloj hasta que el otro alcanza un hito.
  En poll, deadline y oversize se altera el plazo del cliente. La plantilla
  de exito recibe un error y ejecuta UD2 deliberadamente. Se comprueban
  los contadores de plazo y rechazo. En cancel_race se exige exactamente
  una salida valida en Rust por palabra. preempt y lost_fx verifican
  XMM15 bajo desalojo en una variante con trabajo acotado.
- Verde en QEMU para reutilizacion dentro de la pareja. En reuse se
  detienen ambos clientes tras 32 lecturas y se verifican en RAM las
  generaciones 30 y 31 en ambas direcciones. En missing_flush se guardan
  62 y 63. En wrong_stamp repetir el sello 0 impide la segunda lectura.
  En mid_fault se interrumpe LAPIC 2 tras 32 lecturas y se valida el
  prefijo del par. En retry el segundo WAIT consume tras una consulta
  pendiente. En quota la llamada 257 corta la instancia.
- Verde en QEMU para una reapertura. boundary comprueba los doce acuses,
  hojas ausentes y pilas y celdas vacias antes de reconstruir los mapas.
  second_live inmoviliza la nueva pareja antes de escribir las marcas
  y comprueba las dos raices, derechos y pilas. second_fault interrumpe
  solo la segunda pareja. stale_epoch rechaza una base anterior y
  stale_flush conserva la segunda tanda ante acuses caducados.
- Amarillo para nuevas reaperturas, carga sostenida, p99 y fallo
  conjunto de todos los relojes. Los contadores de tiempo de WAIT
  conservan la ultima muestra por servicio y excluyen el retorno a Rust.
- Rojo para transferir esta imagen a metal, mezclar USB o conceder DMA.
  El banco usa direcciones de Q35. La integracion exige inventario
  fisico, aislamiento PCI y AMD-Vi, drenaje y entrega real de IRQ.
  El [informe de congelacion](../../Reports/closure.json) sigue separado.
