# Cooperacion entre CPU y GPU

**Estado de diseno.** El [ensayo MASTER](MASTER-SMP.md) demuestra reparto
de calculo entre CPU virtuales. El perfil grafico aun no existe en la
imagen. Este plan agrega cero bytes al kernel y cero llamadas al ABI.

## Quien decide y quien ejecuta

| Componente | Responsabilidad | Limite |
|---|---|---|
| MASTER en C0 T0 | Admitir procesadores, coordinar el reparto y comprobar resultados | Sin politica de juegos ni privilegios de usuario |
| Ejecutores de CPU | Resolver lotes locales y publicar resultados por generacion | Sin aceptar punteros a codigo como orden |
| Ring 0 en NASM | Hacer cumplir permisos, cuotas, plazos, mapas, interrupciones y retirada | Ningun modelo de CPU o GPU concede acceso por identidad |
| Orquestador de Ring 3 en Rust | Elegir afinidad y prioridad segun objetivos medidos | Solo puede pedir recursos mediante handles |
| VERRANO y driver en Ring 3 | Validar lotes, shaders BSF y dependencias entre colas | Sin escritura libre de memoria ni control general de DMA |
| GPU | Ejecutar programas y distribuir trabajo con sus propios mecanismos de hardware y firmware | Solo los recursos y rangos concedidos |

En CPU hay una imagen NASM comun con estado privado por ejecutor.
La independencia de la GPU significa que puede avanzar sobre un lote sin
intervencion de la CPU por cada instruccion. Un kernel de computo de GPU
es un programa para sus unidades de calculo. No necesita otra copia del
kernel x86-64. El perfil grafico de AMD se definira al identificar la
tarjeta y sus capacidades. La firma Ryzen no identifica una GPU.

## Politica propuesta para juegos

El [plan de rendimiento del MASTER](MASTER-RENDIMIENTO.md) recoge la
experiencia de BMO-X y define como comparar reparto local, afinidad,
robo de trabajo y SMT sin overclock. La politica pertenece a Ring 3.

| Nucleo | T0 | T1 si las mediciones favorecen SMT |
|---|---|---|
| C0 | MASTER | Servicios ligeros |
| C1 | Logica del juego | Trabajos secundarios |
| C2 | Fisica | Colisiones independientes |
| C3 | Preparacion grafica | Construccion de comandos |
| C4 | Audio y entrada | Eventos |
| C5 | Recursos y streaming | Descompresion |

Son candidatos a comparar con reparto libre. C0 T1 comparte recursos
con el coordinador. Si sube la latencia del despacho, dejarlo en reposo.
Los servicios de audio y entrada necesitan plazos y mediciones bajo carga.
En servidor se compararan peticiones por segundo y latencia p99. En el
escritorio se mediran respuesta al usuario, tiempo en reposo y energia.
SMP habilitado permite dejar procesadores disponibles y dormirlos cuando
no haya trabajo. MASTER usa espera acotada y HLT terminal. En [amd_pair](../Ring3/SMP-RUST.md)
el cliente Rust bloquea en WAIT y el par puede despertarlo con una IPI.
Queda medir la latencia de despertarlo bajo carga sostenida.

## Flujo previsto de un cuadro

1. La CPU recibe entrada y simula la escena. Los trabajadores preparan
   lotes y consultan las variantes que el [HOST](../Ring3/HOST.md) empaqueto.
2. [VERRANO](../Ring3/VERRANO.md) valida el formato BSF, recursos y dependencias.
   Las copias deben finalizar antes del primer uso de cada recurso.
3. El servicio propone un envio acotado mediante INVOKE con un handle
   valido. La GPU puede procesar el cuadro N mientras la CPU prepara N+1.
   Solapar computo y graficos solo cuando no haya dependencias pendientes
   y la tarjeta y el ancho de banda lo permitan.
4. El servicio espera una finalizacion identificada por generacion con WAIT.
   Un evento tardio no autoriza reutilizar un recurso nuevo. Acotar los
   cuadros pendientes para evitar acumular retraso de entrada.
5. Si se pierde una finalizacion, cerrar nuevos envios y verificar el
   estado. Retirar permisos, invalidar traducciones y demostrar drenaje
   antes de reciclar memoria. Si falta evidencia, conservar la reserva.

El ABI conserva [WAIT e INVOKE](../ABI.md). Los tipos de objetos graficos
y las operaciones de envio todavia necesitan contrato y pruebas. La
separacion de PCI, DMA e IRQ se rige por la [frontera de drivers](../Dispositivos/DRIVERS-RING3.md).
Ver la [guia RDNA de AMD](https://gpuopen.com/learn/rdna-performance-guide/)
para el solapamiento de colas y sus limites.

## Que podra observar el usuario

La herramienta de hoy lee el registro de QEMU y explica las asignaciones
fijas. El futuro monitor de Ring 3 recibira datos filtrados por sesion
mediante un handle de lectura revocable. Por evento interesa registrar
nucleo, hilo, servicio, motivo, generacion, trabajo pendiente, tiempo de
ejecucion y tiempo bloqueado. Para la GPU se necesitan cola, lote,
dependencia y finalizacion. Excluir direcciones privadas y contenido de
otras sesiones. Medir el coste de muestreo y contar eventos perdidos.

Comparar un hilo por nucleo con SMT, manteniendo escena, resolucion,
controlador y condiciones termicas. Registrar por separado cache fria y
caliente, p50, p95, p99, cuadros tardios y latencia desde entrada hasta
presentacion. A 144 Hz el intervalo es de unos 6.94 ms. Sumar tiempos
de etapas solapadas no da el tiempo real del cuadro. Vatios, julios y
grados requieren sensores y atribucion. No inferirlos del TDP.

**Semaforos.** Verde para las sumas de CPU comprobadas en QEMU. Amarillo
para afinidad, reparto SMT, uso de colas y rendimiento. Rojo para iniciar
DMA grafico, delegar la GPU o afirmar una mejora de FPS sin evidencia.
