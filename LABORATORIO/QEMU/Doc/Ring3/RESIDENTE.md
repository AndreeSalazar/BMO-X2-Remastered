# MASTER residente y recuperacion en QEMU

**Estado qemu.** Dos procesos Rust en LAPIC 2 y 4 conservan pila y raiz
durante hasta 256 intercambios sin crear un proceso por trabajo. La
[04B de metal](../Metal/SONDA-RUST.md) sigue siendo una imagen separada.
No arrancar la variante Q35 en la placa. La [05](../Metal/SONDA-05.md)
usa el reloj de placa y solo recupera una baja voluntaria.

## Recorrido de un trabajo

1. El [cliente Rust](../../ring3/services/master.rs) usa el canal del
   titular. Un servicio procesa hasta 255 lotes de 256 enteros y un FIN.
   La primera respuesta indica disponibilidad. El ultimo intercambio
   devuelve el ultimo resultado. La cuota permite 800 llamadas en 500 ms.
2. En el caso normal el coordinador cancela tras 32 intercambios.
   INVOKE con operacion 4 y dato cero consume el canal vigente y retira
   a su titular. El aviso despierta al par si estaba en WAIT. La baja
   devuelve -2 y cero. El superviviente entrega su cierre. No se suma el
   trabajo parcial a la prueba final.
3. El [BSP](../../kernel/cpu/amd/ryzen_5_5600x/pair/recover.inc)
   examina los dos extremos tras doce recargas. Acepta dos terminaciones
   completas o una cancelacion o #PF de usuario con baja confirmada por
   el par. Se borra estado antes de remapear. Solo el BSP cambia la epoca.
4. La nueva pareja invierte funciones. Cada cliente intenta cancelar y
   cerrar con los dos handles de la primera apertura. Ambos intentos
   deben ser rechazados. Luego vienen 768 llamadas de intercambio y
   una de cierre. Resultado esperado por instancia, 771 llamadas y dos
   rechazos. El oraculo suma todos los enteros y agrega 2^32 al total
   del coordinador. No se acepta una tercera apertura.

## Carril critico y consumo

Todo el NASM de esta variante ocupa el carril critico de revision. La
columna RX cobra cada byte a un solo responsable. La primera pagina
contiene desde _start hasta pair_map. Los cuatro modulos siguientes
usan la pagina de politica. El [manifiesto](../../kernel/manifest.json)
fija instrucciones, huellas, posiciones y dependencias. Los casos se
cotejan en el [informe](../../Reports/amd-resident.json).

| Modulo | RX B | Responsabilidad | Control |
|---|---:|---|---|
| [_start](../../kernel/cpu/amd/ryzen_5_5600x/bootstrap/boot.asm) | 218 | Admitir doce puestos unicos | duplicate |
| [ap_entry](../../kernel/cpu/amd/ryzen_5_5600x/topology/topology.inc) | 373 | Comprobar AMD, SMT y SYSCALL | stepping |
| [check_local](../../kernel/cpu/amd/ryzen_5_5600x/local/map.inc) | 308 | Acotar la reserva y la raiz | no_guest |
| [local_tables](../../kernel/cpu/amd/ryzen_5_5600x/local/tables.inc) | 526 | Separar GDT, TSS e IST por CPU | io |
| [local_tests](../../kernel/cpu/amd/ryzen_5_5600x/pair/entry.inc) | 162 | Atribuir faltas desde la pila IST | foreign_page |
| [timer_open](../../kernel/cpu/amd/ryzen_5_5600x/local/timer.inc) | 959 | Medir y rescatar cada reloj | no_reference |
| [task_start](../../kernel/cpu/amd/ryzen_5_5600x/pair/context.inc) | 547 | Entrar y desalojar Rust en CPL3 | bad_launch |
| [gate_a](../../kernel/cpu/amd/ryzen_5_5600x/pair/gate.inc) | 401 | Verificar retorno y retirar el dominio | bad_stack |
| [notify_peer](../../kernel/cpu/amd/ryzen_5_5600x/pair/wake.inc) | 103 | Avisar al par y dormir en WAIT | lost_ipi |
| [pair_map](../../kernel/cpu/amd/ryzen_5_5600x/pair/memory.inc) | 342 | Compartir solo RX y separar las pilas | stack_nx |
| [channel](../../kernel/cpu/amd/ryzen_5_5600x/pair/channel.inc) | 543 | Arbitrar el turno de entrega y la baja | bad_cancel |
| [send_word](../../kernel/cpu/amd/ryzen_5_5600x/pair/mailbox.inc) | 171 | Alternar celdas y verificar generacion | wrong_stamp |
| [rendezvous](../../kernel/cpu/amd/ryzen_5_5600x/pair/barrier.inc) | 487 | Exigir altas y acuses antes de limpiar | missing |
| [reopen](../../kernel/cpu/amd/ryzen_5_5600x/pair/reopen.inc) | 473 | Validar baja, limpiar y reabrir una sola vez | stale_epoch |

- 5613 B de NASM frente a 5349 B de amd_dispatch. Los 264 B nuevos
  quedan en politica. Parte critica 3939 de 4096 B, margen 157 B.
  ELF de 18704 B. Rust ocupa 727 B en una pagina RX. Pila comprobada
  de 80 B por instancia.
- 92 KiB de datos de Ring 0. Doce paginas de CPU y once de tablas.
  Dos RX del kernel mas 12 KiB de Ring 3 dan 112 KiB reservados.
  Cero paginas adicionales respecto al banco anterior. Sin asignacion
  dinamica ni autoridad de dispositivo.
- El proceso QEMU completo uso 5.3594 y 5.1094 s de CPU en normal y
  repeat, incluidos firmware y emulacion. El [registro](../../Reports/amd-resident.json)
  conserva cada caso por separado. Estos tiempos no miden la carga
  nativa del servicio. Sin medidas de potencia, temperatura ni reposo
  fisico. SMT sigue siendo un modelo sintetico en TCG.

## Semaforos y limites

- Verde en QEMU para 25 arranques, 48 mutaciones de imagen y diez
  rechazos de NASM. clean completa 510 lotes. cancel_wait fuerza el
  bloqueo previo del par. page_recovery lee la pagina de guarda desde
  CPL3 en el intercambio 32 y comprueba la nueva pareja. boundary para
  tras el borrado antes de reinstalar las hojas. missing_flush y
  stale_flush conservan las pilas cuando faltan acuses. quota reduce
  el limite a 32 para forzar la retirada. lost_ipi exige completar
  mediante reloj o retirar por plazo sin fabricar una IPI.
- Amarillo para persistencia indefinida, latencia sostenida y repeticion
  en Ryzen. La concesion se agota. Un servicio permanente necesita
  politica de renovacion, control de reinicios y pruebas de carga.
- Rojo para DMA, USB fisico y entrega de pantalla. Antes de dibujar el
  escritorio en Rust, ensayar en QEMU una superficie acotada y revocable.
  Verificar ancho, alto, paso y longitud sin desborde. Al cancelar,
  cortar la concesion, esperar los acuses y borrar antes de reasignar.
  Ni el compositor ni el lector de paquetes entran en NASM.

## Reproducir

```powershell
python -B -m tools resident_bench
python -B -m tools resident_bench --review
python -B -m tools review_ring0
```

El primer comando arranca maquinas virtuales. Los otros dos comprueban
los informes y los contratos. La rama residente no cambia el medio de
arranque. Ver los [guardianes](../GUARDIANES.md) y el [ABI](../ABI.md).
