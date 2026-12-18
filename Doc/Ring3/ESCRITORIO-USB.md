# Escritorio persistente con teclado USB

El perfil live usa un solo ELF y dos procesos CPL3 en Q35 TCG. La
primera vista es un espacio de trabajo vacio. El [lector](../../ring3/desktop/live.rs)
compone un paisaje y los indicadores. La ventana de QEMU muestra los
pixeles generados dentro del invitado.

![Inicio en el invitado](../../Reports/live-home.png)

## Uso

Desde la raiz ejecutar `python -B -m tools live_bench --show` con el
entorno del proyecto. Dar el foco al invitado. Cerrar la ventana termina
la sesion. El volumen FAT del ensayo es temporal.

| Entrada | Resultado |
|---|---|
| Super izquierda o derecha y Num 1 a 9 | Seleccion absoluta de espacio. Cierra el panel abierto. |
| F2 | Abre o cierra [Cabina](../../Reports/live-cabin.png), ayuda de teclado. |
| F3 | Abre o cierra [Sistema](../../Reports/live-system.png), perfil de la prueba. |
| Esc | Cierra el panel conservando el espacio. |

Los usos HID 0x59 a 0x61 identifican el teclado numerico. La fila superior
queda libre. Mantener Super permite cambiar varias veces. Se consume un
flanco por tecla. Al retirar el teclado, el driver publica liberaciones.
En otra sesion se limpia el conjunto de teclas. El estado dura hasta
terminar el proceso. Los nueve espacios todavia no contienen aplicaciones.

## Del dispositivo al pixel

1. El driver xHCI Rust de input_pair recibe IRQ y escribe una palabra
   por evento en el canal acotado. Su dominio AMD-Vi solo tiene una hoja.
2. El compositor hace WAIT sobre RX. [Spaces](../../ring3/desktop/spaces.rs)
   selecciona pagina y panel. Si no hay cambio visual vuelve a esperar.
   El plazo de WAIT puede vencer sin provocar un dibujo.
3. [Canvas](../../ring3/desktop/compositor.rs) y [Horizon](../../ring3/desktop/horizon.rs)
   producen cada fila XRGB en la misma pagina privada. La fuente se
   comparte como codigo con el perfil de animacion. No hay heap.
4. [La puerta](../../kernel/live/scanline.inc) acepta solo INVOKE 8,
   recurso de pantalla de la generacion vigente y fila 0..599. El handle
   es RX + 4 y se comprueba completo en contexto del lector, con RX vivo
   y canal abierto. Conocer el numero desde el driver no da permiso.
   Al retirar RX se pierde el derecho. La operacion queda limitada a live.
   El perfil con puente conserva sus dos llamadas y su contrato anterior.
5. [El mapa](../../kernel/live/video.inc) se construye con la entrega
   Limine y el inventario ya comprobado. Solo el supervisor tiene una
   vista UC RW NX de video. En una llamada se copian 400 qwords desde
   0x402040 a H + 32 paginas + fila por 3200. El extremo exclusivo es
   1920000 B. Los ultimos 1024 B del mapeo no se copian. La memoria de
   video nunca aparece en la PT del usuario ni en la de E/S.

## Presupuesto

| Partida | input_pair | live |
|---|---:|---:|
| Codigo NASM | 7900 B | 8012 B |
| Critico incluido | 3983 B | 3989 B |
| Datos de Ring 0 | 56 KiB | 56 KiB |
| Driver Rust | 6440 B | 6440 B |
| Lector Rust con constantes | 1032 B | 3900 B |
| Reserva ELF | 23 paginas | 23 paginas |
| ELF en disco | 58184 B | 58288 B |

El beneficio de retirar la marca inicial se reutiliza en validar el mapa
y copiar una fila. El FX del lector pasa a la reserva BSP, entre +512 y
+1024. Sobran 272 B en la pagina de estado. En la pagina privada del
lector hay 64 B de metadatos y 3200 B de linea. Desde 0x402cc0 hasta
RSP inicial 0x402ff8 hay 824 B. El analisis del flujo enlazado mide
432 B de pila, incluidos retornos. Quedan 392 B de margen. Los 92 KiB
de reserva excluyen MMIO, cargador y memoria del emulador.

## Verificacion y semaforos

- Verde QEMU para la [corrida](../../Reports/live.json) de NASM 3.02,
  rustc 1.99.1 y QEMU 11.1.0. Una VM recibe 197 palabras incluidas
  las tres iniciales, con 194 IRQ y 89 dibujos. Las 102 observaciones
  RGB incluyen cambios y entradas ignoradas. Se mantienen ocho vueltas
  de nueve espacios tras desconectar y reconectar. El anfitrion solo
  inyecta teclas, captura y compara con su render de referencia.
- Tres arranques adversos. KB! rechaza pitch antes de programar AMD-Vi.
  KPZ retira permisos tras lectura de DMA o de video por el compositor.
  En la entrada normal se prueban generacion ajena, WAIT sobre pantalla,
  operacion incorrecta, fila 600 y fila con bit 32. El [verificador](../../tools/desktop/live_contract.py)
  comprueba los sitios, destinos y profundidad de pila. El banco aplica
  27 mutaciones de enlace. Se exigen dos compilaciones identicas.
- Amarillo para rendimiento. QEMU consumio 4.7969 s de CPU en 6.6531 s
  de pared durante la secuencia con capturas. El intervalo de reposo de
  0.256 s registro 41 ticks y 0.0 s de CPU segun la resolucion del
  contador. Esto no demuestra consumo cero. Sin vatios, temperatura
  ni tiempos fisicos por proceso. Cada cambio completo cuesta 600
  llamadas y puede mostrar filas de dos cuadros durante la transicion.
- Rojo para instalar en metal, congelar v1.0 o mezclar los permisos con
  unified. Q35 directo no resuelve el grupo PCI del Ryzen.

Ejecutar `python -B -m tools live_bench` para repetir los cuatro arranques.
Con `--review` se verifica el registro y se reconstruyen las referencias.
Con `--record` se guardan las capturas y el informe tras comprobarlos.
El [contrato](../../kernel/live/contract.json) se fija desde el manifiesto,
independiente del registro. El siguiente paso es cursor y foco por espacio.
Antes de conceder superficies a aplicaciones, medir el coste de publicar
un cuadro completo de forma atomica y ensayar cancelacion y recuperacion.
