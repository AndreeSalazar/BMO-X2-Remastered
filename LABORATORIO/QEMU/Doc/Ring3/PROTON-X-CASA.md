# PROTON-X y CASA en Rust

Estado `diseno` en Remastered. Trabajo posterior al cierre del kernel y
al primer cliente del [SDK nativo](HOST.md). Empezar con PE32+ x86-64
y un hilo. Cada API se admite por perfil probado. La compatibilidad
general con Windows sigue fuera de alcance de ese primer perfil.

## Del archivo a la ejecucion

1. El HOST identifica el EXE, las DLL y sus dependencias. Registra las
   importaciones por nombre u ordinal y verifica los artefactos que
   forman parte del paquete. Un simbolo encontrado puede seguir pendiente
   de implementacion o de permiso.
2. El cargador de Ring 3 valida el paquete recibido y reserva recursos
   dentro del perfil concedido. PROTON-X comprueba arquitectura,
   cabeceras, secciones, directorios y rangos de cada modulo.
3. PROTON-X prepara la imagen, ceros y relocalizaciones admitidas.
   Resuelve las importaciones contra DLL verificadas del paquete o
   funciones de CASA declaradas para esa version. Acotar la tabla de
   direcciones de importacion (IAT) y los destinos de cada escritura.
   Rechazar colisiones y simbolos obligatorios ausentes antes de TLS,
   DllMain o la entrada. Nunca sustituir una funcion ausente por exito.
4. Preparar el estado del hilo, pila, almacenamiento local por hilo
   (TLS) y datos del proceso que requiera el perfil. Comprobar los
   permisos finales y los destinos de callbacks antes de saltar.
   El codigo x86-64 admitido se ejecuta en CPL3. PROTON-X proporciona
   el entorno de carga y CASA la parte admitida de la ABI Win64.
5. Al salir o fallar, cancelar las operaciones pendientes y retirar las
   concesiones aunque el EXE no coopere. Antes de liberar memoria impedir
   nuevas llamadas a codigo descargado. Registrar el ultimo paso
   alcanzado y demostrar que otra instancia sigue en marcha.

Mantener fuera del primer perfil importaciones diferidas sin resolver,
carga dinamica, descarga de DLL en uso, TLS multihilo, excepciones de
C++ y desenrollado general de pila. Si una imagen requiere una funcion
todavia ausente, explicar la incompatibilidad y detener su admision.

## Dependencias y fronteras

| Componente propuesto | Requiere | Limite |
|---|---|---|
| Lector PE en Rust | Bytes y aritmetica de rangos comprobada | Sin carga de bibliotecas del anfitrion ni ejecucion. Compartible con HOST. |
| PROTON-X | Lector, plan de memoria, resolvedor de DLL y tabla de CASA | El cargador controla el inicio. No se le otorga acceso global a otros procesos. |
| CASA | Firmas Win64, tipos de datos y una interfaz de Plataforma | Sin dependencia directa de hardware o rutas de syscalls del BMO-X original. |
| Plataforma de prueba | Reloj controlado, eventos sinteticos, superficies en memoria y registro de llamadas | Acredita resultados del banco. No acredita un dispositivo real. |
| Plataforma de destino | SDK, [IPC](IPC.md) y servicios autorizados | La instancia solo recibe los canales y derechos de su perfil. |
| Servicios nativos | Objetos y cuotas por cliente | Entrada, archivos, compositor, audio, red y GPU se prueban por separado. |

Mantener los tipos compartidos y el contrato de Plataforma en modulos
sin dependencia del ejecutor. El cargador conecta las implementaciones.
Separar el analisis del PE y la compatibilidad basica de cualquier
backend grafico. Un programa de consola no debe arrastrar el compilador
de shaders, el rasterizador ni un driver de GPU.

### Familias de funciones de CASA

Usar Rust con `extern "win64"` en las fronteras que lo requieran.
Por cada exportacion declarar DLL, nombre u ordinal, firma, disposicion
de estructuras, errores, propiedad de memoria, callbacks y casos limite.
Verificar pila y registros entre llamantes de distintos compiladores.
Aplicar [Rule-RING3](../Rule-RING3.md) tambien al codigo de compatibilidad.

| API o familia candidata | Implementacion y derecho necesario | Caso adverso |
|---|---|---|
| Kernel32, CreateFileW y ReadFile | Servicio de archivos con raiz, modo y objeto acotados | Ruta fuera de alcance o lectura con un handle cerrado. |
| WriteFile | Derecho de escritura separado y cuota sobre el destino | Un permiso de lectura no autoriza escritura. |
| VirtualAlloc y HeapAlloc | Gestor de memoria y arena privada del proceso | Agotar cuota, pedir W+X o liberar dos veces. |
| CreateThread, reloj y Sleep | Contextos, TLS, cuota y espera con plazo | Rebasar el limite de hilos o perder un servicio durante la espera. |
| User32, MessageBoxW y CreateWindowExW | Texto validado y canal hacia el servicio de ventanas | Sin compositor o canal revocado. Una salida en consola se identifica como simulacion. |
| GDI32, DXGI y D3D12CreateDevice | Superficies y sesion grafica otorgadas al cliente | Recurso de otro proceso, operacion ausente o perdida del dispositivo. |
| WASAPI y red | Sesiones independientes de audio y comunicaciones | Denegar red aunque el programa tenga salida de audio. |
| Bibliotecas de C y C++ | Implementacion y version compatibles, asignadores y excepciones declarados | Simbolo, convencion de llamada o runtime incompatibles. |

Ejemplo. El HOST registra `USER32.dll!MessageBoxW`. PROTON-X enlaza
la funcion de CASA. CASA comprueba la cadena y la delega a Plataforma.
El servicio de ventanas valida la sesion y devuelve la seleccion real o
un error documentado. El kernel solo ve el canal y los objetos admitidos.
Un programa que omita CASA debe encontrar los mismos limites de acceso.

## Steam y juegos

Probar Steam como cliente de Ring 3. Documentar por separado el ABI y
los servicios exigidos por el cliente, sus auxiliares y cada juego.
Para un titulo Win64, PROTON-X resuelve la carga y CASA enlaza las
funciones admitidas con servicios de la plataforma. El adaptador grafico
traduce las operaciones compatibles a [VERRANO](VERRANO.md). Si falta
una funcion obligatoria, registrar el rechazo sin otorgar acceso directo
al hardware. Abrir la tienda no acredita la ejecucion de un titulo.

Para llevar el metodo del [inventario de Doom](PRIMER-JUEGO.md) a Steam,
registrar primero el binario y ABI concretos que se quieren probar; el
cliente, sus auxiliares y un juego tienen inventarios distintos. Por
ejemplo, separar carga de procesos y bibliotecas, archivos instalados
de solo lectura, datos privados de escritura, IPC y red, audio y
presentacion. Para cada grupo anotar: importacion o solicitud observada,
proveedor y alcance, error si falta, y prueba reproducible. Inventario
estatico y actividad observada se registran por separado. Esto es un
orden de integracion, no una lista verificada de requisitos de Steam.
No abrir permisos de red o escritura solo porque un binario los declara.

## Pruebas en orden

1. Comparar vectores en Windows con el banco de Plataforma de prueba.
   Registrar version, datos de entrada, salidas, errores y efectos.
   Separar comportamientos simulados de resultados observados.
2. En Remastered, ejecutar primero un EXE pequeno con una funcion.
   Repetir con una importacion inexistente y demostrar que ningun
   callback se ejecuto. Despues probar una DLL de ubicacion conocida,
   ordinal, TLS y orden de inicializacion. Ampliar a relocalizaciones,
   excepciones y mas hilos solo con pruebas propias.
3. Probar perdida y revocacion del servicio, reinicio, cuotas y
   aislamiento entre dos clientes. Medir tiempo de carga, RAM, coste
   de IPC y progreso bajo carga. Comparar el mismo servicio nativo y
   por CASA con permisos equivalentes.
4. Separar graficos por etapas. Validar comandos y shaders, comparar
   con una salida de referencia en CPU y acreditar por separado envio,
   ejecucion, finalizacion, presentacion y recuperacion en GPU. Registrar
   fotogramas y tiempos. Una captura aislada no demuestra jugabilidad.

## Evidencia de referencia

Los enlaces siguientes apuntan a proyectos hermanos en el entorno de
desarrollo. No son dependencias de construccion de Remastered.

| Proyecto y prueba | Resultado registrado | Limite |
|---|---|---|
| [BMO-X en Ryzen, 13 de octubre de 2026](../../../../../BMO/docs/metal/METAL_2026-10-13.md) | Introduccion de Cyberpunk 2077 a 1280 x 720 mediante CPU, unos 16 segundos por fotograma. | La RTX 3060 dibujo cero lotes del juego en esa corrida. No era jugable. |
| [BMO-X2, informe QEMU](../../../../../BMO-X2/Reports/proton-x-ring3-qemu.json) y [runtime](../../../../../BMO-X2/userspace/runtime/proton-x/README.md) | El EXE de prueba alcanzo la entrada con DLL, ordinal 1, TLS estatico, excepcion de software, reserva de 60 MiB y Sleep. La funcion ausente detuvo la otra muestra antes de entrar. | Un hilo y un perfil acotado. MessageBoxW uso la consola. |
| [Censo de StarCraft en Windows](../../../../../BMO-X2/Reports/proton-x-starcraft-census.json) | Se identificaron MessageBoxW y la exportacion ordinal 1 de ClientSdk.dll. El banco de QEMU preparo el mapa del par. | El caso starcraft registro pe_entry_reached en falso. El juego no arranco en ese banco. |

El [HOST de BMO-X2](../../../../../BMO-X2/tools/host/README.md) separaba inventario
y empaquetado SBEF de la ejecucion compatible. El [cliente de BMO-X](../../../../../BMO/Ultra_userspace/apps/proton-x/Cargo.toml)
reunia cargador, CASA, entorno de usuario, monton, diagnostico, reloj,
texto y graficos. En aquel arbol, [CASA](../../../../../BMO/platform/shared/proton-x-casa/Cargo.toml)
dependia del [cargador](../../../../../BMO/platform/shared/proton-x/Cargo.toml),
que incluia PROMETEO para programas graficos y VERRANO Trama para
rasterizacion. PROTON-X SM86 aportaba un emisor para la RTX 3060 y
un simulador de prueba. La [interfaz de CASA](../../../../../BMO/platform/shared/proton-x-casa/src/lib.rs)
permitia cambiar la Plataforma debajo de las funciones Win64.

Conservar la separacion de responsabilidades y los casos de prueba
como referencia. Rehacer las interfaces sobre el ABI de Remastered.
No copiar codigo ni adoptar dependencias de los arboles anteriores.
