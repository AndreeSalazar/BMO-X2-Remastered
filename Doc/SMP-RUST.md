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
   usar la puerta y al reanudar una tarea. El maximo es de 8210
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
| WAIT 0 sobre el canal | Consulta con plazo y dato cero. Devuelve -4 hasta que ambos tengan una preempcion y el par haya publicado. El exito entrega 1 y pasa a fase 2. |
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
| 24 | Plantilla Rust de 648 B, segmento R, mapeado RX en ambas ramas de usuario |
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
| Mapa y tablas locales | 308 + 503 | Raiz supervisora, GDT e IST |
| Excepciones y reloj | 162 + 868 | Fallos de proceso, calibracion y rescate |
| Contexto y puerta | 503 + 349 | Preempcion, retorno y revocacion |
| Mapa de los servicios | 259 | Ramas bajas y recarga de CR3 |
| Canal y barreras | 359 + 338 | Politica escalar y cierre conjunto |

Se cuentan 3543 B criticos y 697 B auxiliares. Quedan 553 B criticos.
El ELF de 17728 B reserva 112 KiB alineados, con 100 KiB de Ring 0 y
12 KiB de Ring 3. La pila de llamada supervisora usa hasta 40 B al
entrar o retornar a CPL3. El marco de IRQ con GPR ocupa 160 B en IST3.
La espera anidada usa 24 B incluyendo el ajuste de alineacion.

| Caso | Consultas y llamadas totales por instancia | Solape de las sesiones en ms | CPU del proceso QEMU en s |
|---|---|---:|---:|
| normal | 17 y 15 | 5.0887 | 4.6719 |
| repeat | 123 y 42 | 3.3569 | 4.9219 |
| lost_irq | 686 y 630 | 50.1515 | 5.0781 |

El solape se calcula con el menor final menos el mayor inicio, segun
el HPET virtual. Incluye suspensiones. El tiempo de proceso incluye
firmware y emulacion. No hay medidas de potencia ni temperatura fisica.

```powershell
python -B -m tools pair_bench
python -B -m tools pair_bench --review
```

El [banco](../tools/amd/pair_bench.py) enlaza dos veces, contrasta los
[sitios](../kernel/cpu/amd/ryzen_5_5600x/contracts/pair-sites.json)
y prueba 29 mutaciones de contrato. La primera orden ejecuta 23 casos.
La segunda coteja el [informe](../Reports/amd-pair.json) y el enlace.
Solo `--record` sustituye la evidencia.

- Verde en QEMU para dos instancias superpuestas, perdida de IRQ local,
  acuse ausente, denegaciones, aislamiento, cancelacion y baja. El
  control `spin` captura las 5632 entradas de paginacion en uso y al
  final. Ambos procesos son desalojados sin hacer mas llamadas.
- Amarillo para el coste de consultar WAIT. La plantilla realiza trabajo
  acotado entre consultas. Antes de aumentar la carga conviene medir una
  espera bloqueante y probar la carrera entre notificacion y cancelacion.
- Rojo para transferir esta imagen a metal, mezclar USB o conceder DMA.
  El banco usa direcciones de Q35. La integracion exige inventario
  fisico, aislamiento PCI y AMD-Vi, drenaje y entrega real de IRQ.
  El [informe de congelacion](../Reports/closure.json) sigue separado.
