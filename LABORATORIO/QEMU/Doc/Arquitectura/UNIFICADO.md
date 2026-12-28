# Entrada y servicios en una imagen Q35

Estado `qemu`. La variante `unified` de `input_bridge` ejecuta el driver
Rust xHCI, el lector como gestor y dos trabajadores en un solo ELF de
arranque. Solo requiere un BSP. El [informe](../../Reports/unified.json)
conserva las huellas por escenario. El [manifiesto](../../kernel/manifest.json)
y los [sitios](../../kernel/unified/sites.json) cubren 21 intervalos de NASM,
las dos cargas Rust, escrituras, instrucciones especiales y destinos.

## Recorrido de una entrada

1. El driver recibe por INTx, interpreta HID, envia una palabra y espera
   espacio con el protocolo de [entrada](../Dispositivos/ENTRADA-IPC.md). Solo el driver
   ve BAR y DMA en CPL3. El permiso temporal de reset excluye DMA.
2. El lector recibe por WAIT. Los testigos 0x10003 y 0x20003 delimitan la
   sesion de prueba y se excluyen del reparto HID. Una palabra recibida
   no transfiere un permiso. El [gestor Rust](../../ring3/input/services.rs)
   abre un canal por clase con los permisos del perfil.
3. El gestor escribe un testigo en ambos extremos de cada pagina prestada.
   Para cada evento real entrega una palabra al trabajador de teclado o
   raton. El trabajador comprueba su prestamo, la clase y su secuencia
   privada. Responde con el evento y la secuencia. El gestor verifica
   ambos antes de actualizar el estado y diario de entrada.
4. Al perder un trabajador, el gestor recibe el error, comprueba que el
   handle viejo falla y abre otra generacion. En el banco se reenvia el
   evento que no tuvo respuesta. Al perder la sesion USB se revocan ambos
   canales. La reentrada usa nuevas generaciones. La retirada de USB
   conserva la secuencia de cierre PCI, retirada de hojas, invalidacion
   y recibo AMD-Vi. Un recibo incorrecto bloquea la reapertura.

## Contrato local

Se mantienen WAIT=0 e INVOKE=1 en RAX, handle completo en RDI, operacion
en RSI y palabra en RDX. Los codigos de error vuelven por RAX. La
[puerta de servicios](../../kernel/unified/gate.inc) solo se alcanza para
el gestor autorizado. La respuesta requiere el contexto activo y la
instancia exacta. El numero de un token carece de autoridad por si solo.

| Objeto de la sesion | Operacion | Resultado |
|---|---|---|
| Fabrica por slot i, rx + 3 + i | INVOKE 1, dato cero, sesion abierta y slot libre | Canal (generacion << 16) + 16 + i |
| Canal del gestor | INVOKE 1, palabra | Turno sincrono y respuesta por RDX |
| Canal del gestor | INVOKE 2, dato cero | Retirada y borrado de los dos marcos |
| Respuesta del trabajador, canal + 16 | INVOKE 1, palabra | Terminar turno y volver al gestor suspendido |

La PTE privada del slot debe estar presente para usar el canal. Cada
alta incrementa la generacion de 16 bits, conservada en la baja. Al
llegar a 65535 se rechaza otra alta. Sin delegacion, herencia ni permiso
global. Los privilegios del driver y sus cuotas siguen separados.

La entrega directa tiene una peticion en curso como maximo. No hay una
cola adicional por trabajador. El plazo es 50 ms de HPET, comprobado
tambien al contestar. Ante bucle se usa el reloj del planificador. Si
vence se devuelve -5. Si falla el trabajador o la respuesta es ajena
se devuelve -6. El gestor conserva registros, marco y FX. Cada turno
del trabajador entra con registros iniciales y FX limpio. La secuencia
persiste en su pila privada. Este perfil especializa la
[fabrica independiente](../Ring3/SERVICIOS.md) para eventos USB. La prueba de
dos buzones pendientes y continuaciones FX de trabajadores suspendidos
sigue en ese banco. Aqui se reservan los cuatro marcos al enlazar.

## Memoria y coste

| Recurso | Puente de referencia | Variante unificada |
|---|---:|---:|
| RX critica | 4075 B | 4090 B |
| RX auxiliar | 4094 B | 4074 B |
| Codigo total | 8169 B | 8164 B |
| Datos Ring 0 | 68 KiB | 68 KiB |
| Estado dentro de la primera pagina de datos | 4056 B | 3728 B |
| Driver Rust | 6440 B | 6440 B |
| RX del lector, gestor y trabajadores | 1032 B | 2208 B |
| Reserva de Ring 3 con DMA | 28 KiB | 44 KiB |
| RAM con las dos paginas RX de Ring 0 | 104 KiB | 120 KiB |
| ELF | 70648 B | 87016 B |

La primera medicion dejaba 23 B de codigo y 40 B de estado. El primer
intento conjunto excedia el bloque critico en 522 B. El resultado
deja 6 B criticos, 22 auxiliares y 368 B de estado. La puerta nueva
ocupa 490 B. El cuerpo restante ahorra 495 B. Se comparten retornos,
limpieza y tabla activa. RBP y RBX sirven de bases de desplazamiento
corto despues de guardar los registros de usuario. La ruta del puente
pasa a la pagina auxiliar. La validacion de las 30 paginas se hace antes
de construir las tablas. CPUID se comprueba en la entrada. Se conserva
la marca K por 0xe9 y se omite el rectangulo en este perfil de QEMU.
El diagnostico visual se construye por separado.

- Los marcos 0 a 24 conservan las funciones del puente. La pagina de
  estado aloja dos pares token/PTE, el slot activo y el plazo. Los
  primeros 1024 B de la reserva BSP se dividen entre plantilla FX y FX
  del gestor. Las pilas de IST1 e IST2 siguen separadas. Desde el tope
  BSP, los marcos de driver y gestor empiezan a 0 y -512 B, IST3 a
  -1024 B, RSP0 a -1536 B y la entrada del trabajador a -2048 B.
  El marco de entrada ocupa 40 B hacia abajo y queda separado de FX.
- Los pares 25/26 y 27/28 son pila y prestamo. Alias supervisor RW/NX
  para borrado. RX auxiliar en 29. La pila de cada trabajador esta
  en 0x402000 RW/NX. Su unica vista del prestamo es 0x404000 R/NX.
  El gestor usa 0x404000 y 0x405000 RW/NX solo mientras las concesiones
  estan vivas. El codigo RX del marco 22 es comun. El cambio serializado
  con IF=0 recarga CR3 antes de volver a usuario. No se admite SMP.
- La baja individual retira hojas 2 a 5, invalida mediante CR3 y borra
  1024 palabras de 64 bits del par elegido. La baja de sesion borra
  2048 palabras tras retirar las concesiones. Los marcos DMA 21 y 24
  siguen fuera de esos rangos. El nuevo coste en datos de Ring 0 es 0 B.

## Evidencia y limites

Desde la raiz y con el entorno de construccion del proyecto.

```powershell
python -B -m tools unified_bench
python -B -m tools unified_bench --review
python -B tools/review_ring0.py
```

El primer comando reconstruye dos veces, ensaya 42 mutaciones y arranca
73 escenarios y dos capturas QMP. El ELF normal queda en first/entry.elf
del directorio que anuncia. Usar `--record` para renovar el informe tras
pasar la revision. El segundo comando coteja el informe sin arrancar
QEMU. El tercero incluye los bancos anteriores. Nunca distribuir los
ELF de control. Las dos capturas paran una copia antes de entrar al
trabajador para observar las 512 PTE de usuario y las 512 de E/S.

- Verde en QEMU para el escenario integrado. Los cuatro recorridos con
  semilla suman 4096 ciclos. En persistent, 1010 entregas de teclado y
  1563 de raton. Las otras tres cargas incluyen perdida o reinicio.
  Las pruebas adversas fuerzan escritura al prestamo, lectura del
  vecino, lectura de BAR, #UD, bucle, respuesta ajena y handle USB.
  Cada caso conserva el otro canal, sustituye el afectado y comprueba
  dos entregas de teclado y tres de raton sin reiniciar USB.
- Amarillo para rendimiento. En persistent se midieron 5.0782 s de CPU
  de QEMU en 15.8124 s de carga. El ciclo completo con inyeccion y
  observacion QMP tuvo mediana de 12.458 ms y p99 de 28.558 ms.
  En 219 ms de reposo el contador de CPU no registro incremento medible.
  La carga registro 1977 interrupciones del dispositivo. No se puede atribuir
  esa latencia a una syscall ni inferir potencia o temperatura.
- Rojo en metal. Faltan comprobar la topologia real, el alcance de
  las DTE, alias y grupos, el enrutamiento fisico de IRQ y el drenaje.
  Ver [modelo AMD-Vi del Ryzen](../Metal/INVENTARIO-ACPI.md#capacidad-de-la-tabla-en-ryzen).
  La observacion de ocho marcas no valida esta imagen.
