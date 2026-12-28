# VERRANO y BMO Shader Format en BMO-X2_R

Estado `diseno`. BMO-X es el original. BMO-X2_R retoma la experiencia
con una implementacion independiente. Primero se cierra Ring 0. Este
plan agrega 0 B de codigo y datos a la imagen de arranque actual.

La primera GPU fisica prevista para VERRANO es AMD. Quedan por
identificar el modelo y sus requisitos de firmware y colas cuando se
disponga de la tarjeta. Las pruebas NVIDIA de BMO-X son historicas.
La etapa actual de CPU no requiere ese driver ni acceso a GPU.

El [plan de cooperacion CPU y GPU](../CPU/CPU-GPU.md) separa las decisiones
de MASTER, los trabajadores de Ring 3 y las colas de VERRANO. La prueba
de SMP actual usa solo CPU y no concede acceso a una tarjeta grafica.

## Una interfaz nativa para dibujar

La aplicacion nativa pide a VERRANO que dibuje. Puede hacerlo sin
importar Vulkan. VERRANO reune la API, el tratamiento de shaders y la
salida al driver bajo un contrato de Ring 3. Separar los modulos permite
cambiar la GPU o el traductor sin cambiar el juego ni ampliar el kernel.

```text
Fuentes C, C++, Rust -> HOST -> paquete nativo -> SDK VERRANO --------+
                                                                    |
PE x64 -> PROTON-X -> CASA -> adaptador de la API que pide el juego -+
                                                                    |
                                  recursos, estados y lotes VERRANO <+
                                      |                   |
                          referencia por CPU       servicio GPU AMD
                                                          |
                                                 compositor y pantalla
```

- El [HOST](HOST.md) prepara el programa y sus dependencias. El cargador
  nativo comprueba el paquete. Un EXE de Windows conserva sus requisitos.
- [PROTON-X y CASA](PROTON-X-CASA.md) resuelven la carga y las funciones
  extranjeras. Steam es una aplicacion de Ring 3. Separar las pruebas de
  inicio del cliente, inicio de un juego y presentacion jugable. Archivos,
  red, TLS, procesos, ventanas, audio y entrada exigen sus propios servicios.
  Inventariar tambien componentes de 32 bits antes de admitir un paquete.
  Ningun juego, lanzador, DRM o antitrampas recibe permisos de kernel.
- Una aplicacion que exige Vulkan necesita la parte correspondiente de
  esa API. El adaptador debe reproducir recursos, barreras, sincronizacion,
  errores y presentacion. Declarar el subconjunto y fallar ante lo ausente.
  Hacer lo mismo por separado para Direct3D y OpenGL. Evitar traducir
  a Vulkan y de vuelta a VERRANO cuando ya exista una ruta directa probada.
- Vulkan tambien sirve para contrastar una escena en el anfitrion.
  Evaluar DXVK, VKD3D-Proton o Zink solo si compensa ofrecer las funciones
  Vulkan que requieren. Evitar ciclos entre adaptadores y salidas graficas.

## Que lleva un .BSF

El BMO Shader Format es el contenedor del programa grafico.
[SPIR-V](https://www.khronos.org/spirv/) representa el programa intermedio.
Puede ser una entrada portable de VERRANO sin obligar al juego a usar
Vulkan. La GPU necesita codigo para su arquitectura y ordenes del driver.
La cabecera se interpreta en Ring 3. Los lotes y la propiedad de buffers
se gestionan por sesion, fuera del archivo.

Propuesta de campos antes de fijar offsets o una nueva version binaria.

| Grupo | Contenido | Rechazo de prueba |
|---|---|---|
| Cabecera | Firma de formato, version, longitud total, perfil y tabla de secciones | Version desconocida, suma que desborda, secciones solapadas |
| Modulos | Etapa, entrada, rango, hash, capacidades, recursos y limites de especializacion | Un bit alterado, etapa duplicada o recurso fuera del perfil |
| Destino opcional | Arquitectura y revision, ABI del driver, compilador, opciones y huella del origen | Variante de otra GPU o cache obsoleta |

Validar desde una copia estable, con cuotas antes de reservar memoria.
Un hash detecta cambios frente a una referencia confiable. No prueba
que el programa sea seguro. Validar instrucciones, enlaces y limites del
perfil aunque el contenedor sea correcto. Regenerar codigo nativo desde
modulos admitidos o rechazarlo si falta procedencia verificable. El
archivo nunca concede direcciones fisicas, MMIO, handles ni permisos DMA.

## Estatico y dinamico

Son dos caminos para preparar una misma escena. Un shader estatico puede
animarse con datos diferentes en cada cuadro.

| Camino | Trabajo de CPU | Trabajo de GPU |
|---|---|---|
| Estatico | HOST valida y prepara variantes conocidas. Al cargar, comprobar destino y precalentar las necesarias | Mantener recursos residentes y reutilizar programas preparados |
| Dinamico | Actualizar parametros y preparar solo variantes faltantes en segundo plano, con cuota de tiempo y memoria | Seguir ejecutando la variante valida y cambiar al completar las dependencias |

Ejemplo a 60 Hz. Mientras la GPU dibuja el cuadro N, la CPU prepara las
constantes de N+1. Mover la camara cambia una matriz. Si aparece un
material nuevo, buscar su variante por huella, etapa, especializacion,
estado grafico, destino y versiones. Agrupar peticiones iguales. Publicar
la variante completa en un limite de cuadro y conservar la anterior
hasta que termine el ultimo lote que la usa. Si falta una variante,
usar solo una alternativa equivalente comprobada o declarar la espera
o el fallo. Registrar los cuadros tardios incluso durante el primer uso.

La [muestra de Khronos sobre caches](https://docs.vulkan.org/samples/latest/samples/performance/pipeline_cache/README.html)
sirve de referencia para comparar creacion anticipada y durante el dibujo.
Limitar la cola de cuadros para evitar que el trabajo adelantado aumente
la latencia de entrada. Evitar lecturas de vuelta a CPU por cada dibujo.

## Dos llamadas y un servicio GPU independiente

Dos selectores de syscall permiten muchas operaciones en bibliotecas.
El coste depende de cuantos cruces, copias y despertares exige un cuadro.
Proponer un lote de comandos por trabajo, publicado en una cola acotada
con paginas concedidas. Notificar mediante INVOKE al pasar de vacia a
ocupada y usar WAIT al faltar espacio o esperar una finalizacion. Resolver
la carrera entre comprobar y dormir. Probar consumidor lento y cierre.
El [buzon actual](../Dispositivos/ENTRADA-IPC.md) de una palabra solo demuestra IPC de
entrada en Q35. Las colas compartidas de GPU siguen pendientes.

El servicio GPU en Rust administra colas, VRAM, dependencias, plazos y
recuperacion por sesion. Un kernel de computo se ejecuta en la GPU.
Ninguno obtiene CPL0 en la CPU. Antes de enviar, resolver recursos por
propietario y generacion, validar una copia inmutable de los comandos
y construir los paquetes del dispositivo en memoria privada del driver.
No exponer la cola privilegiada a los juegos.

Aplicar [la frontera de drivers](../Dispositivos/DRIVERS-RING3.md). Probar aislamiento
de direcciones GPU entre clientes, aislamiento DMA del dispositivo,
retirada, drenaje y recuperacion por separado. Ante un bloqueo, cancelar
esperas, impedir nuevos envios y aislar los marcos hasta confirmar la
parada. Un presupuesto de CPU por si solo no detiene un lote en la GPU.
El [driver RADV de Mesa](https://docs.mesa3d.org/drivers/radv.html) usa
amdgpu y DRM en Linux. La ruta AMD propia debe resolver esas funciones
en el entorno de BMO-X2_R antes de afirmar soporte.

## Pruebas y semaforos

1. HOST. Validar un triangulo con dos etapas y una textura. Mutar un bit,
   truncar el indice y ensayar una variante de otra arquitectura.
2. Ring 3. Comparar imagen y errores con la referencia por CPU. Probar
   recurso ajeno, generacion caducada, saturacion y perdida del servicio.
3. AMD, fase posterior. Acreditar por separado envio, finalizacion,
   pixeles correctos, presentacion, retirada y recuperacion del dispositivo.
4. Repetir la misma escena y recorrido, con cache fria y caliente, modo
   estatico y dinamico. Incluir materiales nuevos a mitad del recorrido.
   Registrar resolucion, calidad, semilla, equipo, versiones y huellas.

El objetivo es cumplir el plazo del cuadro. A 60 Hz hay 16,67 ms entre
presentaciones y a 120 Hz hay 8,33 ms. Medir p50, p95, p99, maximo,
cuadros fuera de plazo y latencia desde entrada a presentacion. Registrar
tiempo CPU y GPU por separado, solapamiento, espera, compilaciones,
aciertos de cache, cruces de anillo, bytes copiados, RAM y VRAM. No fijar
un reparto 90/10. Una GPU ocupada al 90 % puede aun perder un plazo.
Potencia y temperatura quedan en `null` sin sensores fiables.

- Verde solo para la etapa y el equipo verificados con imagen y tiempos.
- Amarillo en Remastered para VERRANO, BSF, AMD, Steam y fluidez. Sin
  ejecucion propia todavia. No prometer tirones imperceptibles.
- Rojo ante comandos sin validar, recursos ajenos accesibles o reutilizacion
  de memoria con trabajo en vuelo. Bloquear la ruta afectada.

## Antecedentes verificables

- [VERRANO en BMO-X](../../../../../BMO/docs/plan/PLAN_VERRANO.md) ya planteaba API,
  BSF, referencia CPU y destinos GPU. [AYNI](../../../../../BMO/docs/plan/PLAN_AYNI.md)
  exploraba cooperacion entre CPU y GPU.
- [BMO-X2 en Windows](../../../../../BMO-X2/Reports/verrano-texture-bsf-host.json)
  registro 48 cuadros distintos fuera de pantalla con Vulkan y RTX 3060.
  BSF1 contenia dos modulos SPIR-V y cero destinos nativos.
- [BMO-X2 en QEMU](../../../../../BMO-X2/Reports/verrano-bsf-qemu.json) verifico
  esos modulos en CPL3 y rechazo un bit alterado antes del procesamiento
  de texturas. Uso salida de referencia por software. Conservar los casos
  de prueba sin importar codigo ni atribuirlos a Remastered.
