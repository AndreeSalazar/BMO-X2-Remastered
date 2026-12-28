# Semaforos y coste de cada modulo

Cada cambio declara consumidor, beneficio, responsable del estado, prueba
de exito, caso adverso y coste. Separar por responsabilidad antes de que
un archivo supere 1000 lineas fisicas, incluidos comentarios y blancos.
El [control automatico](../tools/core/resources.py) recorre fuentes del kernel,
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

## Riesgo de tocar codigo y coste del fallo

Los [guardianes de Ring 0](GUARDIANES.md) distinguen tres preguntas
inspiradas por L6g de BMO-X. Que arrastra el cambio, que se pierde si
falla y que recurso consume. Un cambio de carril rojo en la puerta de
llamadas sigue siendo critico aunque un control concreto resulte verde.
La [ficha del banco residente](Ring3/RESIDENTE.md) relaciona consumidor,
dependencias, bytes, pruebas adversas, limites y medidas de ejecucion.
Los casos de QEMU y las fotos de metal se conservan por separado.

## Excepciones y carriles de revision

1000 lineas es el umbral ordinario. Si una unidad pesada necesita seguir
junta, registrar su ruta exacta en [line_exceptions.json](../tools/line_exceptions.json).
Una entrada justificada permite longitud sin tope fijo para esa fuente.
Declarar responsable en `owner`, necesidad en `purpose`, por que separarla
dificulta verificarla en `why_indivisible`, riesgos en `risk` y un archivo
de evidencia del proyecto en `evidence`. El verificador rechaza omisiones,
rutas genericas y entradas sin uso. La revision humana evalua la razon.
No exime de presupuestos de memoria, bytes, dependencias ni pruebas.
El registro empieza vacio.

| Carril | Revision y riesgo potencial |
|---|---|
| Critico | Privilegios, DMA, IRQ, destinos de retorno. Rojo ante acceso sin verificar. Exige prueba adversa y retirada. |
| Integracion | Driver y ABI. Amarillo al cambiar topologia, reconectar bajo carga o usar una excepcion de longitud sin revisar. Exige escenarios reproducibles. |
| Recursos | RAM, CPU y energia. Medir reposo y carga por separado. Amarillo si faltan sensores o atribucion. Rojo si se excede un presupuesto obligatorio. |

Una prueba verde de IRQ10 en Q35 no cambia el rojo de activar ese mapa
en metal. Valorar por separado impacto y probabilidad. Sin muestras de
campo se registra incertidumbre, nunca un porcentaje inventado.

## Medida reproducible

- **RAM.** Registrar bytes enlazados, redondeo por pagina, pilas, BSS,
  tablas y buffers. Contar una vez cada marco. Separar MMIO, memoria
  virtual de la maquina y reservas del anfitrion.
- **CPU.** Los bytes y el numero de instrucciones estaticas ayudan a
  revisar cada modulo. El tiempo acumulado de usuario y kernel del
  proceso QEMU en Windows incluye firmware, emulador y todos sus hilos.
  Puede superar el tiempo de pared. No atribuirlo al driver ni a un
  nucleo fisico. La espera normal usa HLT. El sondeo acotado se reserva para
  inicializar, completar comandos y recuperar el controlador.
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

Para el perfil visual [boot_cost.py](../tools/boot/boot_cost.py) exige que
cada intervalo RX empiece en una instruccion y tenga un unico dueno.
Cobrar HLT de relleno y rutas inactivas al modulo. No sumar el hueco
de alineacion en disco a la holgura de la pagina RAM. Rechazar saltos
o caidas al relleno. Clasificar por separado puertos de depuracion y
escrituras PIC/PIT. El control UD2 se limita a QEMU. Un resultado
positivo solo cubre ese recorrido. La [revision](../tools/boot/check_boot.py)
contrasta importes, identidad de los tres archivos y evidencias. Un
cambio de imagen vuelve a amarillo la observacion fisica aplicable.
