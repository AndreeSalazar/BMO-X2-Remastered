# Arranque animado del escritorio en QEMU

**Verde en Q35 para una secuencia por arranque.** [Inicio](../../Reports/desktop-qemu.png)
sale del monitor virtual. El [informe](../../Reports/desktop-qemu.json)
registra 20 arranques. La imagen usa un BSP, 128 MiB de RAM virtual y
el perfil AMD de prueba. No se instala en disco fisico.

## Del bloque al monitor

1. [NASM](../../kernel/display/boot.asm) valida CPU, formato XRGB de
   800 por 600, paso de 3200 B y rango de video informado por Limine.
   Instala tablas propias, pilas con guarda, excepciones y plazo xAPIC.
2. [Rust](../../ring3/desktop/qemu/display.rs) se ejecuta en CPL3. El mismo
   programa tiene dos roles sucesivos. El productor dibuja con
   [render_block](../../ring3/desktop/render/region.rs) en una pagina RW NX.
   El receptor obtiene esa misma pagina R NX y el borrador privado RW NX.
   Copia 32 filas por bloque salvo en la ultima banda, donde copia 24
   y comprueba que las ocho restantes esten a cero.
3. La [puerta](../../kernel/display/turn.inc) solo acepta INVOKE 1,
   operacion 6 o 7 segun turno, o 4 para cancelar. Exige resultado cero,
   RIP y RSP previstos y el handle de ese turno. La generacion es
   determinista y solo vale en el contexto activo de este arranque.
   Retira la concesion y recarga CR3 antes del siguiente rol.
   Limpia la pila por turno y la pagina antes de cada nuevo dibujo.
4. Tras 25 por 19 bloques y 950 turnos, el mismo binario recibe hasta
   64 invocaciones privadas con operacion 8, una por cuadro. Solo aqui
   coinciden pagina de trabajo y cuadro RW NX. La [intro Rust](../../ring3/desktop/render/intro.rs)
   usa aritmetica entera. En los primeros 44 cuadros abre el monitor sobre
   la ciudad. Los 20 restantes descubren el escritorio desde el centro.
   La prueba conserva el ensamblado inicial de 475 bloques como ejercicio
   del prestamo. Al reutilizar el borrador para la intro, Rust vuelve a
   dibujar cada bloque una vez durante la apertura. Se paga trabajo extra
   para conservar la prueba sin reservar otro cuadro.
5. La [presentacion](../../kernel/display/present.inc) retira ambos prestamos
   y recarga CR3 antes de copiar 240000 pares de pixeles desde RAM a video.
   Desmonta video y la vista del cuadro. Entre exposiciones duerme en HLT
   hasta el pulso xAPIC de 2500000 cuentas del banco. El plazo de ejecucion
   de CPL3 se rearma solo desde el retorno de reposo comprobado. Tras
   1014 turnos retira toda la vista de usuario, limpia pila, pagina y
   borrador y para. El monitor conserva el escritorio.
6. Limine 12.11.3 usa [timeout cero y modo quiet](../../kernel/boot/limine.conf).
   El firmware puede mostrar su propia entrada. Se conservan los errores
   criticos de [Limine](https://raw.githubusercontent.com/limine-bootloader/limine/v12.11.3/CONFIG.md).
   El [diagnostico 05](../Metal/SONDA-05.md) tiene su propia configuracion
   y no ejecuta la intro.

[Vista APNG en el anfitrion](../../Reports/desktop-intro.png). Se genera
con el mismo Rust a 50 ms por cuadro y una pausa final de 1800 ms.
Solo la vista previa se repite. El tiempo es de presentacion de la
muestra, no una medicion de cadencia del invitado.

## Coste por imagen

| Recurso | Medida y motivo |
|---|---|
| NASM | 2171 B criticos (+212 B). 13 paginas de datos (52 KiB) para estado, tablas, excepciones y pilas. |
| Rust | 10517 B de texto y 616 B constantes. Cuatro paginas con alineacion (+4096 B). Pila de 4096 B con profundidad calculada de 848 B. |
| Transferencia | Una pagina de 4096 B reutilizada 475 veces. 1945600 B de capacidad acumulada, 25600 B de relleno en la ultima banda. |
| Borrador | 469 paginas privadas, 1920000 B visibles y 1024 B de relleno. Permite cancelar sin mostrar un cuadro parcial. |
| Total | 475 paginas de usuario (1900 KiB). Con codigo y datos del supervisor, 489 paginas (1956 KiB). ELF de 29248 B. Se excluyen firmware, cargador y video. |
| CPU | 71.2034 segundos de CPU de QEMU en 20 arranques con firmware. Sin medicion de FPS, vatios ni temperatura. |

## Reproduccion y semaforo

Desde la raiz del proyecto con las [dependencias del banco](../../tools/README.md).

- `python -B -m tools display_bench --show` comprueba Inicio y abre QEMU.
  La animacion se ejecuta una vez. Cerrar la ventana para terminar.
- `python -B -m tools display_bench` repite los 20 arranques en build/host.
- `python -B -m tools display_bench --review` repite el doble enlace y
  compara manifiesto, [sitios](../../kernel/display/sites.json), informe
  y captura sin arrancar QEMU. Reservar `--record` para renovar evidencia.

**Verde.** El [verificador](../../tools/desktop/display_contract.py)
mide la pila y comprueba dependencias, instrucciones, destinos y permisos.
El [banco](../../tools/desktop/display_bench.py) exige tres rechazos de
macro NASM y 28 controles de cambios binarios. Los cinco arranques con
desplazamientos 0, 300, 800, 1600 y 0 igualan los cuadros del
[anfitrion](../../Reports/desktop-host.json) pixel por pixel.
En Inicio, 57 capturas intermedias del monitor coinciden con los cuadros
6 a 62 de la [referencia](../../tools/desktop/intro_preview.rs) numerada
desde cero. El banco exige al menos doce coincidencias distintas en orden,
incluyendo logotipo y apertura. Las otras posiciones se verifican al final.

**Verde para el rechazo.** CPU incompatible y paso incorrecto paran
antes del prestamo. Plazo vencido, cancelacion tras 475 turnos, handle
anterior tras 948, operacion o pila incorrectas, escritura de solo lectura,
guarda, lectura de cuadro privado o del supervisor y ejecucion en NX
dejan el monitor negro. Se rechaza tambien la lectura de video por
el cliente. Cancelar tras 970 turnos o usar un permiso caducado tras
1013 conserva el ultimo cuadro completo, indices 19 y 62 respectivamente. Se cotejan las tablas finales y el borrado en RAM
en los casos que instalaron la raiz propia.

**Amarillo.** Falta integrar [los acuses SMP](SUPERFICIE.md) con el servicio
[residente](RESIDENTE.md), conservar el cuadro visible entre actualizaciones,
recuperar la sesion y esperar en WAIT. Los cinco destinos son arranques
independientes. No se han medido fluidez ni ausencia de desgarro al copiar.

**Rojo.** Sin teclado, raton, DMA, controlador GPU ni autorizacion para
metal. Mantener separada la [SONDA 05](../Metal/SONDA-05.md).
