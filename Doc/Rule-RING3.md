# Rule-RING3 de ORQUESTADOR

Estado `diseno` para aplicaciones y compatibilidad. Primero completar el
[cierre de Ring 0](Rule-RING0.md#5-criterio-de-congelado). Las sondas
existentes conservan sus contratos de prueba. El perfil de una aplicacion
solo avanza con evidencia propia en Remastered.

La [vista del escritorio](Ring3/ESCRITORIO.md) es un banco de memoria
del anfitrion. Solo acepta un prestamo mutable acotado. Prohibir usar
la direccion del framebuffer, puertos o handles inventados desde Rust.
Cotejar paso, recorte, memoria y rechazo sin escrituras en caso de error.

## 1. Limite entre anillos

Ring 0 permanece en NASM x86-64 con [WAIT = 0 e INVOKE = 1](ABI.md).
El kernel impone aislamiento, tiempo y autoridad sobre recursos. El
[HOST](Ring3/HOST.md) interpreta artefactos. El cargador y los servicios Rust
de Ring 3 interpretan paquetes, formatos, protocolos y bibliotecas.
[PROTON-X y CASA](Ring3/PROTON-X-CASA.md) son clientes de esos mecanismos.

- Un formato, compilador, DLL, API grafica o aplicacion nueva debe
  poder incorporarse con cero codigo y cero tablas propias en Ring 0.
  Prohibido aumentar el despacho con nombres de API, rutas, filtros de
  ejecutables o comandos de dispositivos.
- Verificar la misma huella del codigo privilegiado y sus contratos en
  las dos rutas. Una imagen completa puede cambiar al sustituir el
  cliente. Registrar ambas identidades y explicar las diferencias.
- Cobrar los marcos, tablas, handles y esperas a la instancia que los
  necesita. Un perfil sin recursos suficientes falla antes de iniciar.
  Si falta un mecanismo privilegiado comun, documentar consumidor, coste,
  efecto, retirada y prueba adversa. Reabrir el perfil bajo
  [Rule-RING0](Rule-RING0.md) antes de modificarlo.

Para un [driver v0.1](Dispositivos/DRIVERS-RING3.md), verificar el
contrato con el HOST antes del arranque del perfil. Cada mecanismo
debe declarar usuario, cuota, fallo y retirada. No aceptar versiones
desconocidas ni completar campos omitidos con permisos por defecto.

## 2. Autoridad de una instancia

1. El manifiesto del paquete declara necesidades. Un servicio de politica
   de Ring 3 puede consultar al usuario, reducirlas o denegarlas.
   Ring 0 comprueba cada concesion efectiva. Ningun permiso se obtiene
   por ser HOST, cargador, runtime, escritorio, proceso padre o administrador.
2. Entregar solo los extremos de [IPC](Ring3/IPC.md) y objetos necesarios.
   Aplicar [INVOKE](INVOKE.md) a cada uso. Sin root, comodin, herencia
   implicita ni delegacion fuera del perfil demostrado. Un argumento
   numerico en un mensaje no transfiere un handle.
3. Mantener separados los identificadores Win64, los objetos del
   servicio y las capacidades del kernel. Resolver un identificador en
   la tabla de su instancia y comprobar tipo, vigencia y operacion.
   Cerrar dos veces o presentar un valor de otro proceso debe fallar.
4. Tratar al programa y al runtime que comparte su espacio de direcciones
   como una misma unidad de confianza. Una comprobacion dentro de CASA
   no protege al servicio frente a un cliente que la omite. El servicio
   receptor valida la autoridad del canal y el alcance de la solicitud.
   Mantener fuera de ese espacio los privilegios de otros clientes.
5. Respetar cuotas de memoria, hilos, canales, mensajes y tiempo. Resolver
   saturacion y cancelacion con plazos y errores declarados. Retirar los
   extremos, resolver esperas y limpiar estado al morir el cliente. El
   reinicio recibe una identidad nueva. Probar los tokens anteriores.

## 3. Rust, memoria y dependencias

- Separar lectores puros de la parte que ejecuta, escribe o usa servicios.
  Reservar `std` para los perfiles que lo soporten. En destino declarar
  la necesidad de `no_std`, asignador, pila, TLS, estado de CPU y politica
  de panico. No incluir una dependencia del anfitrion por accidente.
- Cada bloque `unsafe` requiere un contrato local de origen, longitud,
  alineacion, propiedad, alias, vigencia y errores, segun corresponda.
  Encapsular la frontera de llamadas externas. No dejar escapar un
  panico Rust por Win64 ni desenrollar marcos sin soporte comprobado.
- Comprobar aritmetica, rangos completos, permisos y terminadores antes
  de interpretar datos externos. No conservar prestamos sobre memoria
  mutable ajena al esperar o llamar a codigo de la aplicacion. Copiar
  entradas inestables a una reserva acotada antes de validarlas y usarlas.
- Aplicar W^X tambien durante la carga. Preparar en datos no ejecutables,
  retirar alias de escritura y comprobar permisos finales antes de
  callbacks o entrada. Datos, pila y monton quedan NX. Denegar acceso a
  MMIO, IRQ y DMA salvo concesion de [driver](Dispositivos/DRIVERS-RING3.md) comprobada.
- Registrar por modulo consumidor, dueno, interfaz, dependencias directas
  y transitivas, versiones, caracteristicas, licencia, procedencia y
  huellas. Revisar scripts de construccion y macros de compilacion como
  codigo del anfitrion. Mantener separados perfiles de prueba y destino.
  Rechazar ciclos entre componentes y dependencias sin justificacion.
- BMO-X y BMO-X2 son evidencia historica. Disenar contratos propios.
  No enlazar sus arboles, importar sus nodos ni copiar su codigo.

### Graficos y compatibilidad

- [VERRANO](Ring3/VERRANO.md) es la interfaz grafica nativa propuesta.
  El lector BSF, la validacion SPIR-V, los adaptadores de API, el
  compositor y el driver GPU pertenecen a Ring 3. Steam y sus juegos
  obedecen las mismas cuotas y permisos que las demas aplicaciones.
- Separar datos variables de codigo ejecutable. Validar recursos y
  comandos estables antes de publicar el lote. Conservar cada recurso
  hasta confirmar el fin de sus usos o aislarlo si se pierde el dispositivo.
- Registrar por separado la referencia CPU, el envio, la finalizacion
  en GPU y la presentacion. Medir plazos y latencia con cache fria y
  caliente antes de aceptar una optimizacion.

## 4. Pruebas de admision

| Caso | Evidencia minima |
|---|---|
| Programa nativo y PE compatible | Un servicio concede la misma operacion a ambos y la deniega al retirar el handle. |
| Solicitud directa al servicio sin pasar por CASA | El cliente sigue limitado por el canal y por el servicio. No obtiene el recurso de otro proceso. |
| Entrada truncada, puntero invalido o callback que falla | Error acotado o retirada de la instancia. Otro cliente sigue progresando. |
| Cliente lento o servicio perdido | Plazo, cancelacion o cierre observable. No se filtran marcos, handles ni mensajes al reiniciar. |
| Dependencia ausente o ABI distinto | Rechazo antes de ejecutar el paquete. Registrar la dependencia exacta y el motivo. |
| Nueva API o productor | Mismo codigo privilegiado y mismo ABI. Medir cambios de espacio y tiempo por componente. |

Aplicar [semaforos y modularidad](SEMAFOROS.md). El umbral es 1000 lineas
por fuente, salvo excepcion individual justificada y registrada. Cada
modulo declara prueba positiva y adversa, bytes de codigo, RAM reservada
y pico usado, CPU en reposo y carga, latencia y coste de IPC. Separar
coste del HOST, emulador, aplicacion y servicios. Sin medida fiable de
energia, potencia o temperatura registrar `null`.

Rojo bloquea el uso afectado ante autoridad indebida, W+X, corrupcion o
presupuesto excedido. Amarillo identifica evidencia incompleta. Verde
solo acredita el caso y el perfil ensayados. Mantener la secuencia
`diseno -> host -> qemu -> metal -> congelado`.

## Foco y puntero del escritorio live

- El compositor es el unico escritor del espacio activo, su posicion y
  su foco. Al cambiar se recupera el par guardado. Las teclas y botones
  fisicos pertenecen a la sesion de entrada y se liberan al retirarla.
- Mover el puntero no cambia el foco. Un flanco izquierdo selecciona
  como maximo un destino. No repetir el clic en el espacio de llegada.
  Recortar la punta antes de buscar destinos y el dibujo al publicar.
- Una seleccion local no concede autoridad ni entrega entrada a otra
  aplicacion. Antes de enrutar a terceros se exigira un handle vigente.
- Comparar el cuadro visible con un dibujo completo tras cada evento
  del [ensayo de raton](Ring3/ESCRITORIO-USB.md), tambien al desconectar,
  recortar en bordes y restaurar los nueve espacios.

## Superficie de aplicacion

- En [apps](Ring3/APLICACIONES.md) el compositor guarda un handle por
  espacio. Solo entrega el flanco izquierdo dentro del area enfocada.
  Un panel conserva prioridad. Recuperar el prestamo al regresar incluso
  con el panel abierto. Al perder la sesion descartar los handles locales.
- La aplicacion recibe un comando escalar y un token de respuesta.
  Sus referencias privadas terminan antes de responder. El gestor solo
  lee la superficie tras una entrega correcta y limita cada pixel a RGB.
- No conservar referencias al cambiar de dueno. Ante error borrar el
  handle local. Comprobar la primera entrega sobre memoria limpia, los
  vecinos, las generaciones y el RGB de los nueve espacios en QEMU.

## Entrega por regiones y preparacion del intercambio

- Solo el compositor transforma una mascara local en filas de pantalla.
  Limitar el rango a [0,600), eliminar solapes y cubrir tanto la posicion
  anterior como la nueva. Una mascara vacia no avanza el cuadro. Un
  formato ajeno obliga a repintar la superficie visible completa.
- Marcar pendiente antes de la primera fila. Una entrega fallida nunca
  autoriza la marca final. Publicar la palabra alineada con Release solo
  tras la ultima respuesta satisfactoria. La marca mide el avance dentro
  de la sesion y no confiere derechos sobre el dispositivo.
- El intercambio local requiere dos prestamos exclusivos del mismo
  tamano. Una sola preparacion pendiente, serial sin vuelta, rechazo
  de confirmaciones duplicadas y reparacion tras cancelar o fallar.
  No publicar el reverso mientras el consumidor mantenga una referencia.
- Cotejar los cuadros completos, incluso los omitidos. Medir aparte las
  filas copiadas, el tiempo del emulador y la RAM de cada perfil.
  El [ensayo de regiones](Ring3/APLICACIONES.md) no demuestra sincronizacion
  con el barrido de una pantalla fisica.
