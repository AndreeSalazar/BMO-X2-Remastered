# MangoHud en BMO-X2_R

Estado: variante Q35, no imagen normal ni prueba fisica. No se instala
el binario Linux/Windows de MangoHud ni se captura informacion del
equipo anfitrion. BMO integra una adaptacion freestanding en Ring 3
del modulo de FPS del proyecto original. Fuente exacta y licencia
[MIT](../../third_party/mangohud/LICENSE) bajo
[third_party/mangohud](../../third_party/mangohud/UPSTREAM.json).

## Contratos

| Parte | Entrada | Salida y limites |
| --- | --- | --- |
| Recibo de pantalla Q35 | Handle de la generacion activa, INVOKE 8, fila 0..599 | El mismo permiso copia una fila. Solo la fila 599 devuelve el contador HPET, despues de la copia. Los rechazos no devuelven marcas; no hay nueva syscall ni mapa de HPET en Ring 3. |
| Adaptador Doom | Exito en las 600 filas consecutivas y contador valido de la ultima | Recibo local por valor con generacion, secuencia, reloj y marca. El kernel confirma la ultima fila, no que hubo un flip atomico. |
| Metricas MangoHud | Recibos consecutivos HPET de 10 ns/tick | Ventana acotada de 120 intervalos; rechaza otro reloj, secuencia repetida o invertida y regreso de tiempo. Una nueva generacion o un salto reancla la ventana. |
| Panel Ring 3 | Copia de las metricas de cuadros anteriores | Escribe solo el rectangulo 576x42 de la banda superior. El resto de la pantalla coincide con Doom sin panel. No toca MMIO, USB, filesystem, red ni otras apps. |

El FPS medio es el inverso del intervalo medio entre recibos
(como AVG de MangoHud); la cifra en ms es el ultimo intervalo.
P95/P99 son percentiles de tiempo de cuadro, no porcentajes de CPU,
y aparecen cuando hay al menos 20/100 muestras respectivamente.
La frecuencia se mide al terminar la copia a VGA virtual. **No es el
refresco fisico del monitor ni la velocidad que lograra el Ryzen.**
Sin `--clock`, Doom conserva el reloj simulado. Con `--clock`, el
motor consulta HPET por su canal valido de entrada, sin consumir el
buzon ni depender de que VGA termine un cuadro. GPU, temperatura y
potencia se omiten: no hay una fuente valida para esas metricas.

## Reproducir

- `python -B -m tools mangohud_check`: fuente, licencia, controles de
  recibos, valores numericos, ventana llena y recorte de dibujo.
- `python -B -m tools doom_usb_live --hud`: comprobacion QEMU de
  monitor, USB y testigos de HPET, reporte JSON y capturas VGA.
- `python -B -m tools doom_usb_live --show --hud`: ventana de prueba.
  El juego abre enfocado; F5 suelta la entrada y F4 la recupera. Sin cambios de arranque.

Siguiente: mover este consumidor al compositor persistente cuando
publique recibos de cuadro. Primero comparar coste del panel
encendido/apagado con la misma carga; luego medir MASTER.
