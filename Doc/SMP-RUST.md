# Dos servicios Rust en SMP

Estado **qemu** para `amd_pair`. El [servicio](../ring3/services/pair.rs)
es una plantilla Rust sin biblioteca estandar. Dos instancias arrancan
en CPL3 sobre LAPIC 2 y 4, en nucleos virtuales distintos. El BSP 0
coordina las barreras. Los otros nueve puestos participan en el alta
y la invalidacion. Todo [Ring 0](../kernel/cpu/amd/ryzen_5_5600x/pair)
se ensambla con NASM. Ningun objeto Rust se enlaza con la RX del nucleo.

## Que se ejecuta

1. Limine entrega doce puestos al arranque comun. El perfil verifica la
   identidad AMD virtual, CPUID, NX, SYSCALL, las bases y las paginas.
   QEMU TCG usa la hoja 0Bh y avisa sobre SMT en el modelo sintetico.
   La prueba contrasta los seis pares de hilos con QMP.
2. Cada CPU prepara GDT, TSS, IDT, IST y reloj. El BSP abre la sesion
   tras doce altas. Se usan xAPIC local y HPET de Q35 como en el
   [ensayo de reloj](SMP-LOCAL.md). No se activa un dispositivo USB.
3. Cada ejecutor autorizado tiene LSTAR propia. Antes de escribir en
   SYSCALL cambia a la pila de su puesto. La continuacion unica es
   400005h con RSP 402FC8h. Los selectores de usuario son CS 33h y
   SS 2Bh. Una interrupcion deduce el puesto desde IST3. Los GPR de
   usuario nunca eligen la tabla de derechos.
4. Un turno vencido guarda 15 GPR, los cinco campos del marco y 512 B
   de FX. El supervisor carga FX limpio, duerme un pulso con IF acotado
   y restaura la tarea interrumpida. Comprueba CS, SS, RIP, RSP, flags
   y dominio activo. RF se limpia en el marco de usuario. El perfil
   admite x87, MMX y SSE2, sin OSXSAVE ni migracion.
5. Cada instancia tiene una sesion de 500 ms de HPET comprobada al
   usar la puerta, al revisar WAIT y al reanudar una tarea. El maximo es de 16
   solicitudes por instancia. El vencimiento puede observarse despues
   del plazo, en la comprobacion siguiente. No es tiempo real duro.

## Contrato del canal

El banco fija dos extremos de una palabra de 64 bits y un permiso de
finalizacion por instancia. El identificador de canal es 10000h mas el
LAPIC y el de finalizacion es 20000h mas el LAPIC. Son valores publicos.
La [puerta](../kernel/cpu/amd/ryzen_5_5600x/pair/channel.inc) valida el
token completo contra la concesion del contexto local, el tipo, la
generacion fija y el estado. Los valores y operaciones solo pertenecen
a este perfil. No hay alta dinamica, delegacion ni reutilizacion.

| Peticion | Condicion y efecto |
|---|---|
| INVOKE 1 sobre el canal | Publicar una sola palabra antes de la fase 1. Un unico escritor por buzon. |
| WAIT 0 sobre el canal | Fase 1, RDX cero. RSI de 0 a 25000000 ticks HPET. Cero consulta. Un plazo positivo permite bloquear. Exito entrega 1 y pasa a fase 2. |
| INVOKE 2 sobre el canal | En fase 2 y con dato cero devuelve la palabra ajena y retira el token. |
| INVOKE 3 sobre el permiso de cierre | Acepta el resultado de Rust tras consumir o cancelar. Termina la instancia. |

El valor de prueba es el canal XOR 5A5Ah. Rust comprueba la palabra del
otro extremo y su propia marca de pila. Devuelve la palabra recibida
rotada siete bits a la izquierda y combinada con la marca mediante XOR.
El verificador reconstruye ambos resultados. Por instancia hay ocho
rechazos esperados, incluidos un token ajeno, uno retirado, un bit alto
de mas, una segunda publicacion y un selector que solo coincide en sus
32 bits bajos.

Si el par falla antes de completar WAIT, el receptor observa la baja,
pierde su canal y recibe -2. En el control `one_fault`, LAPIC 2 sufre
#UD. Rust en LAPIC 4 confirma que el extremo ya no vale y entrega su
marca local con el permiso de cierre. La sesion completa registra fallo.

### Como se duerme sin perder una publicacion

Los servicios ejecutan un WAIT por mensaje con plazo de 250 ms. Los
otros WAIT de la plantilla prueban argumentos o permisos invalidos.
El dato y el registro viven en RAM WB supervisora. Cada CPU reutiliza
40 B de su pagina en los desplazamientos 64 a 83, 92 a 95, 204 a 211
y 232 a 239. El auxiliar solo lee HPET para decidir el plazo. La
[entrega de la IPI y el reposo](../kernel/cpu/amd/ryzen_5_5600x/pair/wake.inc)
pertenecen a la pagina critica.

1. El productor escribe la palabra y pone el bit 0 de EVENT del receptor
   con LOCK BTS. Una baja por fallo pone el bit 1. El receptor registra
   su espera poniendo el bit 2 con LOCK BTS. La operacion conserva
   publicaciones y bajas anteriores. Solo se admite una generacion.
2. El receptor comprueba la sesion y trata de cambiar atomicamente
   5 a 8 con LOCK CMPXCHG. Esto concede una lectura. Si la baja llego
   primero, el receptor retira el canal, marca 16 y devuelve -2. Si
   llega despues de la concesion, 8 pasa a 10 y la palabra sigue
   disponible hasta la lectura. El BSP conserva el buzon hasta la barrera.
3. Solo 4 puede vencer. Si el plazo se alcanza sin evento, cambiar 4 a 0
   atomicamente y devolver -4 sin retirar el canal. Si otro nucleo cambio
   la palabra, resolver su aviso. El evento visible al revisar tiene
   prioridad sobre el plazo relativo. El limite de sesion prevalece.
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
anaden a las cuatro del [perfil anterior](SMP-LOCAL.md).

| Paginas del ELF | Propietario y uso |
|---|---|
| 0 | Ring 0 RX critica |
| 1 a 12 | Una pagina por CPU para directorio, tablas locales, registros, FX y pilas |
| 13 a 16 | PML4 A y tres tablas compartidas de la rama alta supervisora |
| 17 a 19 | Rama baja A |
| 20 a 23 | PML4 B y rama baja B |
| 24 | Plantilla Rust de 521 B, segmento R, mapeado RX en ambas ramas de usuario |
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
de reserva. Las PTE estan ausentes y las dos marcas se conservan en
memoria fisica. El cierre queda bloqueado. No hay reciclaje por timeout.
Una NMI en este perfil es terminal. La NMI de retirada de amd_local
no se aplica a marcos de usuario.

## Coste y evidencia

| Modulos | Bytes | Motivo |
|---|---:|---|
| Entrada y topologia | 218 + 373 | Directorio, firma y capacidades |
| Mapa y tablas locales | 308 + 526 | Raiz supervisora, GDT e IST |
| Excepciones y reloj | 162 + 916 | Fallos de proceso, IPI, calibracion y rescate |
| Contexto y puerta | 503 + 393 | Preempcion, retorno y revocacion |
| Aviso y bloqueo | 103 | ICR dirigido y HLT con reloj de respaldo |
| Mapa de los servicios | 259 | Ramas bajas y recarga de CR3 |
| Canal y barreras | 509 + 338 | Arbitraje de WAIT y cierre conjunto |

Antes se contaban 3543 B criticos y 697 B auxiliares. Ahora son 3761 B
criticos y 847 B auxiliares. Quedan 335 B criticos. El coste adicional
es de 368 B de codigo y cero paginas. Rust ocupa 127 B menos.
El ELF de 17880 B reserva 112 KiB alineados, con 100 KiB de Ring 0 y
12 KiB de Ring 3. La pila de llamada supervisora usa hasta 40 B al
entrar o retornar a CPL3. El marco de IRQ con GPR ocupa 160 B en IST3.
La espera anidada usa 24 B incluyendo el ajuste de alineacion.

| Caso | HLT dentro de WAIT en 2 y 4 | IPI recibidas en 2 y 4 | Solape en ms | CPU de QEMU en s |
|---|---|---|---:|---:|
| normal | 0 y 0 | 0 y 0 | 1.1453 | 4.7812 |
| repeat | 0 y 0 | 0 y 0 | 1.1366 | 5.0156 |
| wait_first | 0 y 2 | 0 y 1 | 0.4631 | 5.0781 |
| reverse | 2 y 0 | 1 y 0 | 0.5667 | 4.7031 |
| lost_irq | 0 y 5 | 0 y 1 | 0.4972 | 5.2969 |
| lost_ipi | 0 y 2 | 0 y 0 | 0.4219 | 5.1094 |
| lost_both | 0 y 6 | 0 y 0 | 0.3825 | 5.1875 |

Cada fila registro 12 llamadas por servicio, incluidos ocho rechazos
de control. La version anterior de lost_irq registraba 686 y 630. Se
elimino el sondeo de Rust y se separo el testigo de preempcion. Estos
recuentos miden trafico de la ABI. La carga y el orden de arranque
cambiaron. Con ambos avisos suprimidos, la espera de LAPIC 4 duro
29.039 ms segun HPET, incluida la demora inducida al inicio del emisor.
En deadline, 5 ms pedidos se observaron a los 5.9891 ms.

El solape se calcula con el menor final menos el mayor inicio, segun
el HPET virtual. Incluye suspensiones. El tiempo de proceso incluye
firmware y emulacion. No hay medidas de potencia ni temperatura fisica.

```powershell
python -B -m tools pair_bench
python -B -m tools pair_bench --review
```

El [banco](../tools/amd/pair_bench.py) enlaza dos veces, contrasta los
[sitios](../kernel/cpu/amd/ryzen_5_5600x/contracts/pair-sites.json)
y prueba 38 mutaciones de contrato. La primera orden ejecuta 36 casos.
La segunda coteja el [informe](../Reports/amd-pair.json) y el enlace.
Solo `--record` sustituye la evidencia.

- Verde en QEMU para dos instancias superpuestas, perdida de IRQ local,
  acuse ausente, denegaciones, aislamiento, cancelacion y baja. El
  control `spin` captura las 5632 entradas de paginacion en uso y al
  final. Ambos procesos son desalojados sin hacer mas llamadas.
- Verde en QEMU para WAIT inmediato, bloqueo en ambos sentidos, IPI
  tardia, perdida de IPI con y sin reloj local, consulta, vencimiento,
  exceso de plazo y fallo del par antes y despues de publicar. El
  [control de orden](../tools/amd/pair_order.asm) usa 27 B en el relleno
  de la pagina critica solo en variantes del banco. Demora el arranque
  de un servicio con el reloj hasta que el otro alcanza un hito.
  En poll, deadline y oversize se altera el plazo del cliente. La plantilla
  de exito recibe un error y ejecuta UD2 deliberadamente. Se comprueban
  los contadores de plazo y rechazo. En cancel_race se exige exactamente
  una salida valida en Rust. En la corrida guardada gano la entrega
  (EVENT 10). En after_send gano la baja (16). preempt y lost_fx verifican XMM15 bajo
  desalojo sin exigir que un mensaje disponible espere un turno.
- Amarillo para reuso del canal, carga sostenida, p99 y fallo conjunto
  de todos los relojes. El coste de una espera medido dentro de la
  puerta excluye la vuelta a Rust.
- Rojo para transferir esta imagen a metal, mezclar USB o conceder DMA.
  El banco usa direcciones de Q35. La integracion exige inventario
  fisico, aislamiento PCI y AMD-Vi, drenaje y entrega real de IRQ.
  El [informe de congelacion](../Reports/closure.json) sigue separado.
