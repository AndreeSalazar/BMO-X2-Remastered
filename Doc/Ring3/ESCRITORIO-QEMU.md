# Un cuadro de escritorio en QEMU

**Verde en Q35 para un cuadro por arranque.** [Inicio](../../Reports/desktop-qemu.png)
sale del monitor virtual. El [informe](../../Reports/desktop-qemu.json)
registra 17 arranques. La imagen usa un BSP, 128 MiB de RAM virtual y
el perfil AMD de prueba. No se instala en disco fisico.

## Del bloque al monitor

1. [NASM](../../kernel/display/boot.asm) valida CPU, formato XRGB de
   800 por 600, paso de 3200 B y rango de video informado por Limine.
   Instala tablas propias, pilas con guarda, excepciones y plazo xAPIC.
2. [Rust](../../ring3/desktop/display.rs) se ejecuta en CPL3. El mismo
   programa tiene dos roles sucesivos. El productor dibuja con
   [render_block](../../ring3/desktop/region.rs) en una pagina RW NX.
   El receptor obtiene esa misma pagina R NX y el borrador privado RW NX.
   Copia 32 filas por bloque salvo en la ultima banda, donde copia 24
   y comprueba que las ocho restantes esten a cero.
3. La [puerta](../../kernel/display/turn.inc) solo acepta INVOKE 1,
   operacion 6 o 7 segun turno, o 4 para cancelar. Exige resultado cero,
   RIP y RSP previstos y el handle de ese turno. La generacion es
   determinista y solo vale en el contexto activo de este arranque.
   Retira la concesion y recarga CR3 antes del siguiente rol.
   Limpia la pila por turno y la pagina antes de cada nuevo dibujo.
4. Tras 25 por 19 bloques y 950 turnos, el [cierre](../../kernel/display/present.inc)
   retira todo acceso de usuario. Solo el supervisor copia 480000 pixeles
   al monitor. Desmapea video, limpia pila, bloque y borrador y entra en HLT.
   El cliente nunca recibe direcciones fisicas ni acceso al monitor.
   El protocolo comprueba los turnos. La prueba externa verifica los pixeles.

## Coste por imagen

| Recurso | Medida y motivo |
|---|---|
| NASM | 1959 B criticos. 13 paginas de datos (52 KiB) para estado, tablas, excepciones y pilas. |
| Rust | 6821 B de texto y 616 B constantes. Tres paginas con alineacion. Pila de 4096 B con profundidad calculada de 624 B. |
| Transferencia | Una pagina de 4096 B reutilizada 475 veces. 1945600 B de capacidad acumulada, 25600 B de relleno en la ultima banda. |
| Borrador | 469 paginas privadas, 1920000 B visibles y 1024 B de relleno. Permite cancelar sin mostrar un cuadro parcial. |
| Total | 474 paginas de usuario (1896 KiB). Con codigo y datos del supervisor, 488 paginas (1952 KiB). ELF de 25152 B. Se excluyen firmware, cargador y video. |
| CPU | 57.5313 segundos de CPU de QEMU en 17 arranques con firmware. Sin medicion de FPS, vatios ni temperatura. |

## Reproduccion y semaforo

Desde la raiz del proyecto con las [dependencias del banco](../../tools/README.md).

- `python -B -m tools display_bench --show` comprueba Inicio y abre QEMU.
  La vista es estatica. Cerrar la ventana para terminar.
- `python -B -m tools display_bench` repite los 17 arranques en build/host.
- `python -B -m tools display_bench --review` repite el doble enlace y
  compara manifiesto, [sitios](../../kernel/display/sites.json), informe
  y captura sin arrancar QEMU. Reservar `--record` para renovar evidencia.

**Verde.** El [verificador](../../tools/desktop/display_contract.py)
mide la pila y comprueba dependencias, instrucciones, destinos y permisos.
El [banco](../../tools/desktop/display_bench.py) exige tres rechazos de
macro NASM y 22 controles de cambios binarios. Los cinco arranques con
desplazamientos 0, 300, 800, 1600 y 0 igualan los cuadros del
[anfitrion](../../Reports/desktop-host.json) pixel por pixel.

**Verde para el rechazo.** CPU incompatible y paso incorrecto paran
antes del prestamo. Plazo vencido, cancelacion tras 475 turnos, handle
anterior tras 948, operacion o pila incorrectas, escritura de solo lectura,
guarda, lectura de cuadro privado o del supervisor y ejecucion en NX
dejan el monitor negro. Se cotejan las tablas finales y el borrado en RAM
en los casos que instalaron la raiz propia.

**Amarillo.** Falta integrar [los acuses SMP](SUPERFICIE.md) con el servicio
[residente](RESIDENTE.md), conservar el cuadro visible entre actualizaciones,
recuperar la sesion y esperar en WAIT. Las cinco capturas son arranques
independientes. No se han medido fluidez ni ausencia de desgarro al copiar.

**Rojo.** Sin teclado, raton, DMA, controlador GPU ni autorizacion para
metal. Mantener separada la [SONDA 05](../Metal/SONDA-05.md).
