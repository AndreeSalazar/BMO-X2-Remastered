# Semaforos y coste de cada modulo

Cada cambio declara consumidor, beneficio, responsable del estado, prueba
de exito, caso adverso y coste. Separar por responsabilidad antes de que
un archivo supere 1000 lineas fisicas, incluidos comentarios y blancos.
El [control automatico](../tools/resources.py) recorre fuentes del kernel,
drivers, HOST, herramientas y manifiesto. Excluye salidas de compilacion,
entornos y evidencia generada. El limite no sustituye la revision de
cohesion. Dividir por propiedad de datos y contratos de llamada.

| Color | Decision | Ejemplo |
|---|---|---|
| Rojo | Bloquear el uso afectado hasta corregirlo y repetir la prueba | DMA sin dominio, retorno invalido, exceso del presupuesto o uso de direcciones Q35 en metal |
| Amarillo | Admitir solo experimentacion acotada. Registrar la incertidumbre y que falta medir | Consumo sin sensor, reinicio del servicio sin probar |
| Verde | Aceptar la propiedad concreta en el perfil que paso controles positivos y negativos | Una hoja activa y ninguna despues del cierre en el banco AMD-Vi |

Un color califica una propiedad con su evidencia. Un fallo critico
prevalece sobre las demas pruebas y bloquea la integracion de ese uso.
Un dato ausente sigue amarillo. No asignar probabilidades sin muestras.
El verde de un banco nunca promueve una imagen a metal o congelado.

## Medida reproducible

- **RAM.** Registrar bytes enlazados, redondeo por pagina, pilas, BSS,
  tablas y buffers. Contar una vez cada marco. Separar MMIO, memoria
  virtual de la maquina y reservas del anfitrion.
- **CPU.** Los bytes y el numero de instrucciones estaticas ayudan a
  revisar cada modulo. El tiempo acumulado de usuario y kernel del
  proceso QEMU en Windows incluye firmware, emulador y todos sus hilos.
  Puede superar el tiempo de pared. No atribuirlo al driver ni a un
  nucleo fisico. El sondeo activo tiene coste aun sin eventos.
- **Energia y calor.** Tomar lecturas del paquete CPU antes y despues
  del grupo de pruebas si LibreHardwareMonitor u OpenHardwareMonitor las
  publican. Separar W, J y grados Celsius. Sin sensor o sin atribucion
  se guarda null. Nunca convertir TDP o porcentaje de CPU en temperatura.
  Para comparar modulos en metal registrar energia inicial y final,
  intervalo, carga de referencia en reposo, ambiente, frecuencia y
  refrigeracion. Repetir bajo las mismas condiciones, informar potencia
  media como diferencia de energia dividida entre segundos y registrar
  muestras termicas independientes. Dos lecturas aisladas no dan el pico.

El [inventario](../Reports/resources.json) guarda motivo y caso por modulo,
coste en RAM y medidas del banco. `python -B tools/checkpoint.py --record`
renueva el informe al superar los controles. Conservar perfiles y huellas
antes de comparar dos corridas.
