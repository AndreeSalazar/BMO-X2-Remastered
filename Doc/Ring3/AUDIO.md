# Audio: voces, mezcla y reloj

Estado: PCM verificado en Q35. No hay dispositivo de audio en este
perfil ni se instala nada en metal. El sumidero del banco produce una
captura, no reproduce por los altavoces.

## Lo que se rescata del BMO-X original

Revision local original: `6076bdefe`. Se revisaron
`docs/maestro/AUDIO_MAESTRO.md`, `docs/plan/PLAN_AUDIO.md`,
`platform/shared/bmo-amplificador/src/voces.rs` y el puerto
`toolchain/lang/c/expansion/doom/sobre/doomgeneric/bmo_sonido.c` /
`bmo_musica.c`. El original separa sonidos breves (voces sobre un banco
prestado) del flujo PCM, y da prioridad a la cadencia del consumidor.
El diario reporta un endpoint USB abierto a 48 kHz en Ryzen; abrirlo
por si solo no demuestra sonido audible. La leccion de la musica fue
no gastar el presupuesto del cuadro sintetizando la partitura.

BMO-X2_R conserva el reparto, no copia el driver ni lleva el mezclador
a Ring 0. Un servicio de Ring 3 reproduce voces; solo el futuro driver
posee el endpoint, IRQ y DMA. No se usa un beep como prueba de audio.

## Primer contrato

- **Banco y voz.** Efectos DMX desde el WAD de solo lectura, con rango,
  longitud, formato y frecuencia comprobados antes de tocar. Hasta 16
  voces con volumen y paneo, remuestreo lineal por fase entera y suma de
  mayor ancho; se satura una vez al convertir a S16.
- **PCM y entrega.** Stereo S16 a 48 kHz, 240 cuadros de audio por bloque
  (5 ms), cuatro bloques fijos. El productor llena la ranura y publica
  un recibo con generacion y secuencia. El consumidor recibe una vista
  de solo lectura; la ranura no vuelve al productor hasta liberarla.
  Cola llena no sobreescribe. Vacia entrega silencio y cuenta la falta.
  Un nuevo canal no acepta recibos viejos.
- **Reloj y limites.** El banco llama al sumidero desde las esperas HPET,
  no desde la salida de video. Mezclador y sumidero aun comparten
  contexto Ring 3: la prueba registra el atraso del servicio, no
  promete tiempo real. La copia al WAV existe solo para QMP.

## Evidencia

`python -B -m tools audio_contract_check` prueba cola llena, ranura
retenida, generacion caduca, cancelacion, silencio contado, paneo,
remuestreo y saturacion.

`python -B -m tools doom_usb_live --clock --audio` habilita el modulo
SFX de Doom, deja la musica apagada, envia Ctrl por el USB virtual y
extrae 80 bloques (400 ms) producidos por el invitado. Un oraculo
independiente coteja el primer bloque con el lump DSPISTOL de Freedoom.
El reporte incluye pico, saturacion, vacios y atraso. El WAV y la
licencia de Freedoom quedan junto al reporte del banco.

Siguiente hito: consumidor periodico que no dependa de que Doom vuelva
de una llamada, backend de audio virtual con DMA contenido y una
prueba audible de continuidad bajo carga. Medir primer sonido y cortes
del dispositivo antes de musica, efectos de escritorio o metal.
