# Contratos reutilizables de Ring 3

Diseno de trabajo para BMO-X2_R. Doom es el primer cliente, no quien define
el ABI general. El adaptador traduce sus formatos; reloj, entrada, video y
recursos conservan reglas comunes para cualquier app. No se proponen
syscalls nuevas ni cambios al binario de Ring 0. Los nombres de estado
de esta nota describen resultados; no fijan numeros ni firmas del ABI.

## Prioridad 1: cuadros completos

- **Quien puede publicar:** el titular de la superficie y su generacion
  vigente. El compositor valida formato, dimensiones, paso de fila y
  longitud dentro del prestamo antes de leer. Para Doom, el adaptador usa
  XRGB8888 de 640 x 400, 1024000 bytes contiguos.
- **Cuando se puede reutilizar:** en el primer backend, una llamada
  sincrona devuelve exito solo tras consumir o copiar el cuadro completo.
  Al volver no conserva el puntero de la app. Con entrega asincrona, aceptar
  una solicitud no implica que se haya mostrado ni que se pueda reutilizar
  la superficie: confirmar liberacion aparte, con su misma generacion.
- **Si no se puede publicar:** por falta de cupo, formato invalido o
  generacion retirada, no se mezcla el cuadro nuevo con el visible. Se
  conserva el ultimo valido; el productor puede seguir sin encolar trabajo
  ilimitado. Si no se sabe si un dispositivo sigue leyendo, no se recicla el
  prestamo. Este contrato no promete atomicidad en una salida por filas.
- **Aceptacion con compositor real:** mostrar A y medir su huella RGB;
  ocupar el destino y rechazar B; verificar que la imagen sigue siendo A
  pixel por pixel. Liberar el destino, publicar C y confirmar su huella.
  Reutilizar el bufer origen tras la confirmacion y comprobar que C sigue
  intacto. Tras reabrir, rechazar una confirmacion de la generacion anterior.
- **Evidencia actual:** el [banco de Doom](PRIMER-JUEGO.md) usa un proveedor
  simulado y verifica todos los pixeles. El ensayo de la [salida real del
  escritorio](PRESENTACION.md) queda pendiente; cambiar una referencia en
  memoria no demuestra que la salida haya cambiado de frente.

## Reloj monotono y espera

- **Quien proporciona tiempo:** el servicio expone milisegundos monotonos
  de 64 bits; no se usa la hora civil ni se infiere el paso del tiempo de
  un evento de teclado. El adaptador Doom entrega los 32 bits bajos.
- **Como espera la app:** una espera positiva calcula un plazo acotado y
  cede ejecucion; cero no bloquea. Una notificacion no se confunde con
  haber alcanzado el plazo: si no cancela la espera, volver a esperar por
  el tiempo restante sin sondeo activo. Normalizar unidades en el
  proveedor, no en cada app.
- **Aceptacion:** cruzar el desborde de 32 bits; comprobar que el contador
  de 64 bits no retrocede. Inyectar un aviso antes del plazo, comprobar que
  otro servicio progresa durante la espera y distinguir aviso, vencimiento
  y cancelacion en la evidencia.
- **Evidencia actual:** el contador corto y la delegacion se probaron
  con reloj simulado; el bloqueo real se verifica al integrar el
  [contrato IPC](IPC.md).

## Teclado y foco

- **Quien recibe:** el gestor entrega transiciones de pulsacion y
  liberacion en orden, una vez por evento, a la sesion con foco. El
  adaptador mapea esas transiciones a los codigos de Doom. Los atajos del
  escritorio no se entregan al juego.
- **Si cambia la sesion:** al perder foco, desconectar o desbordar una cola
  que impida garantizar la secuencia, liberar teclas activas o emitir un
  estado explicito de reinicio equivalente. No mezclar eventos viejos con
  la generacion que recibe el nuevo foco; no sintetizar una pulsacion al
  volver.
- **Aceptacion:** mantener avance, cambiar de espacio con Super + 1,
  soltar fuera y volver: la app queda quieta hasta otra pulsacion. Repetir
  con desconexion y cola llena. La otra app no recibe la liberacion de una
  tecla que nunca recibio como pulsada.
- **Evidencia actual:** el [banco de Doom](PRIMER-JUEGO.md) consume
  pulsacion y liberacion simuladas. Foco y recuperacion deben pasar por el
  [gestor real del escritorio](ESCRITORIO-USB.md).

## Archivos prestados

- **Quien lee:** la app recibe un handle y una longitud, no el disco. El
  IWAD es de solo lectura. Escritura y persistencia requieren permisos
  separados sobre un espacio privado; no se deducen de poder leer.
- **Si falla:** una ruta no concedida, escritura al IWAD o rango invalido
  se rechazan sin modificar el contenido. Cerrar o revocar invalida el
  prestamo. Un futuro guardado no reemplaza la version vigente hasta
  completar la nueva.
- **Aceptacion:** leer MAP01, rechazar ruta ajena y modo escritura; al
  integrar un servicio de archivos, comprobar ademas el rechazo de
  una generacion retirada. Para persistencia futura, probar guardar,
  interrumpir un reemplazo y recuperar el ultimo guardado valido al
  reiniciar la misma imagen de QEMU.
- **Evidencia actual:** `python -B -m tools doom_iwad --stdio` prueba el
  WAD prestado en RAM. No existe un filesystem para Doom en este banco.

## Ficha para agregar otro contrato

| Campo | Que anotar |
| --- | --- |
| Cliente y proveedor | Quien pide, quien decide y quien conserva el recurso. |
| Concesion y limites | Handle, generacion, unidades, longitud, cuota y plazo aplicables. |
| Exito | Que efecto se ve y cuando se puede reutilizar el recurso. |
| Rechazo y baja | Que se conserva, que se limpia y que acuse tardio se ignora. |
| Evidencia | Comando, caso positivo, caso negativo y alcance: host, QEMU o metal. |

Para arrancar con una sola tarea: implementar y probar A/B/C sobre el
compositor de Ring 3. Mantener ese ensayo independiente de que Doom ya
sea jugable. No elevar un contrato a integrado por pasar un banco simulado.
