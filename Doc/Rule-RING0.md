# Rule-RING0 de ORQUESTADOR

ORQUESTADOR es la secuela de BMO-X. Su kernel x86-64 se construye desde cero
en NASM puro. El sistema de destino arranca desde UEFI y usa su propio ABI.
UEFI y el cargador provisional entregan la maquina al kernel. Las
herramientas del anfitrion terminan su trabajo antes de esa entrega.

La version operativa de estas reglas vive en el manifiesto, el enlazador y
el verificador. Las pruebas de CPU completan lo que se puede comprobar en
los bytes. Una regla escrita se considera pendiente hasta tener evidencia
para el mecanismo concreto.

## 1. Modulos y dependencias

El [inventario anterior de BMO-X2](../../BMO-X2/Reports/ring0-inventory.json)
ya distinguia sondas, prototipos y firmware. En ORQUESTADOR esa distincion
gobierna lo que puede llegar al ELF. Una sonda da evidencia del mecanismo
que prueba. Introducirla en la imagen exige su propio contrato, presupuesto
y caso negativo.

- Ring 0 contiene entrada, CPU, excepciones, memoria, ABI y tiempo. Cada
  modulo existe por una necesidad privilegiada identificada y tiene un
  propietario para su estado. Archivos, red, audio, UI, drivers, adaptacion
  de aplicaciones y formatos de programas pertenecen a Ring 3 y al HOST
  segun su funcion.
- La autoridad de Ring 3 se representa con handles. Cada concesion cobra
  derechos para un objeto y un contexto concreto. El ABI carece de root,
  permiso global y rutas de excepcion por identidad. El
  [contrato ABI](ABI.md) define admision, delegacion y retirada. Aplicar
  la [regla de INVOKE](INVOKE.md) antes de agregar objetos u operaciones.
  Los comandos de aplicacion y de dispositivos se interpretan en Ring 3.
- Cada modulo declara en `kernel/manifest.json` fuente, includes, enlace
  cuando aplique, bytes, SHA-256, instrucciones, escrituras, sitios
  especiales, evidencia y caso negativo. Las huellas cubren tambien los
  archivos que realmente intervinieron en el ensamblado y enlace.
- Un modulo llama por un punto de entrada declarado. La dependencia tiene
  un sentido y una razon. Mantener el grafo aciclico, con contratos
  compartidos bajo un dueno y dependencias de desarrollo fuera de la imagen.
  Un include con codigo forma parte del presupuesto del modulo que lo
  ensambla. Los ciclos o includes nuevos requieren cambiar el contrato.
- Usar simbolos en ingles, fuentes ASCII, anchos definidos y nombres de
  campos para offsets. Una macro que emite codigo declara efectos,
  clobbers y coste en el modulo consumidor. Las rutas NASM del manifiesto
  son relativas a la raiz, sin espacios y con nombres en minuscula.
- Nada llega a la imagen por arrastre. Revisar simbolos, secciones,
  relocaciones, permisos y destinos en el binario enlazado. El perfil
  general exige cuatro cargas. RX y RW/NX de Ring 0, una R/NX para Rust
  y otra RW/NX para tablas de E/S y un marco de transferencia.
  El perfil independiente [ACPI](Arquitectura/PLATAFORMA.md) exige siete cargas
  verificadas. RX del kernel, estado y tablas RW/NX, cliente R/NX de
  entrega, copia de MADT RW/NX de entrega, IDT R/NX, segunda RX de
  NASM y arena RW/NX para la segunda PT y pila. Tras CR3 solo A obtiene una vista R/NX temporal de la copia. Los perfiles no
  se acumulan. Rechazar identidades, tamanos o permisos distintos.
  El perfil [input_pair](Dispositivos/ENTRADA-IPC.md) exige seis cargas. RX y
  RW/NX del kernel, entrega R/NX del driver, dominio RW/NX y entrega
  R/NX del lector y reserva, mas RX auxiliar de inventario, reloj e IRQ.
  Antes de cada IRETQ instalar solo las hojas
  del dueno activo. La cola de AMD-Vi nunca se utiliza como pila.
  Solo el codigo NASM entra en los segmentos RX del kernel. El cliente Rust
  tiene su propia huella y permisos de usuario tras el cambio de CR3.
- Cada peticion de un driver debe expresarse primero con un recurso
  compartido por clase de privilegio. El codigo de control del dispositivo
  vive en CPL3. La [frontera de drivers](Dispositivos/DRIVERS-RING3.md) fija las
  condiciones para MMIO, IRQ, DMA y retirada.

### Sonda del BSP para el Ryzen

- La [sonda visual](Metal/SONDA-BSP.md) usa el perfil AMD del Ryzen 5 5600X.
  El ABI sigue independiente del fabricante. Ninguna firma de CPU
  concede acceso a un recurso. No agregar rutas Intel a este perfil.
- Solo el BSP, sin peticion MP, IPI, PCI ni cambios de CR o MSR. Verificar
  las condiciones de CPUID antes de leer APIC_BASE. Conservar la entrega
  del cargador durante la muestra. La unica salida de puerto es 0xE9.
  Limitar las escrituras a estado, pila y panel GOP comprobado.
- Dos cargas, una RX de hasta 4096 B y otra RW/NX de dos paginas.
  Rechazar otra firma, BSP distinto de cero, LAPIC habilitado repetido
  o mascara incompleta. Separar la hoja 0Bh del ensayo virtual y los
  datos reproducidos de la hoja AMD que se debe observar en la placa.
- La sonda no acredita el estado individual de los AP en metal. No
  trasladar los resultados a SMP ni a la entrega de USB B.

### Sonda MASTER y APIC 02

- El perfil independiente [ryzen_ap](Metal/SONDA-AP.md) solicita MP xAPIC.
  La sonda BSP 01 conserva su contrato sin MP. Cargar dos segmentos,
  RX critico hasta 4096 B y RW/NX de tres paginas. Una para estado y una
  por pila de BSP y AP 02. No reutilizar el estado tras un vencimiento.
- Antes de publicar, verificar mapa, MADT, BSP, topologia, rangos de
  tipo 5, alineacion, ausencia de solapamientos, doce ID unicos y destinos
  AP vacios. Dos sitios CMPXCHG admiten solo las entradas enlazadas de
  reposo y de AP 02. Nunca sobrescribir un destino ocupado.
- Diez AP solo marcan su bit atomico y llegan a HLT sin pila propia.
  El 02 comprueba por CPUID su ID y nucleo en pila privada. Publicar
  el recibo despues de los datos. Solo el BSP escribe el panel. Exigir
  mascara FFA, ID 2, nucleo 1 y acuse 1. Rechazar espera agotada.
- Sin IPI propios, CPL3, MMIO de dispositivos, concesiones DMA ni IRQ
  habilitadas por la sonda. Verificar los doce HLT en QEMU. La foto
  acredita llegada a la instruccion previa al reposo, sin medir energia.

### Sonda 03 de doce hilos

- Solo [ryzen_ipi](Metal/SONDA-IPI.md) tiene autorizados 65536 B de datos en
  QEMU y en la placa Ryzen de referencia. Usar doce paginas privadas
  incluyendo resultados, pilas y tablas locales y cuatro de paginacion.
  Cargar RX y RW/NX. Cobrar todo RX como critico dentro de 4096 B.
- Mantener las comprobaciones MP de la sonda 02. Publicar solo ipi_entry
  una vez por AP por CMPXCHG. Verificar identidad local, habilitacion
  xAPIC y memoria antes de escribir LAPIC. Sin PCID, PGE ni LA57. Exigir
  WP, NX y PAT para WB y UC. El mapa de trabajo no admite HPET, PCI ni
  framebuffer. Restaurar CR3 de entrega solo en el BSP al cerrar.
- Un alias con guarda por pila. GDT, TSS, IDT e IST independientes.
  El BSP conserva IF=0. Solo abrir IF en STI HLT CLI del AP con respaldo
  de una sola cuenta. IPI fija 50, fisica y unicast. Un emisor, un envio
  pendiente. Exigir los doce listos antes del primer envio y ocho rondas
  exactas de once acuses. Validar marco, ISR y generacion antes de EOI
  y cerrar IF en el marco. El reloj 49 solo permite parada por error.
- Una espera agotada impide la ronda siguiente. No reutilizar puestos.
  Probar guarda, perdida, ICR ocupado y marco incompatible. Separar en
  la evidencia el reposo previo, la llegada de IPI y la parada terminal.
  Quedan fuera CPL3, DMA, entrega de dispositivos y ahorro electrico.

### Inventario PCI para prueba fisica

- El [diagnostico metal_probe](Metal/PRUEBA-PCI.md) consume 32 KiB de datos
  dentro del limite ordinario. Las dos cargas RX y RW/NX son privadas.
  Cobrar todo RX como critico y verificar cada salto, llamada, escritura
  y referencia, incluidas las implicitas y el mapa de parada.
- Mantener IF a cero y un solo BSP. Aceptar exclusivamente los cuerpos
  ACPI cotejados. Limitar el recorrido a ocho buses secundarios por rama,
  256 funciones por bus, 48 capacidades convencionales y 64 extendidas
  por funcion. Ante discrepancia, cerrar el recorrido con el codigo de fase.
- Prohibir escrituras PCI y AMD-Vi. Solo IOREGSEL admite cambios
  temporales de 32 bits para leer ID, version y RTE. Restaurar antes de
  decidir. Prohibir cambios de IOREGWIN, activacion o entrega de IRQ,
  DTE, bus maestro y handles. Contar permisos heredados por separado.
- Validar formato, paso y prestamo de pantalla. Despues de recorrer
  hardware retirar la ventana UC, dibujar bajo el mapa de entrega y
  detenerse con CR3 privado. La evidencia de QEMU y los paquetes de
  control se mantienen separados de la fotografia del Ryzen.

### Tablas privadas de USB B

- Solo [usb_b](Metal/USB-B.md) dispone de 176 KiB de datos. Conservar los
  32 KiB de la sonda y dedicar los otros 144 KiB a ocho segmentos
  independientes. No transferir la excepcion al kernel integrado.
- Aplicar las restricciones de metal_probe. La tercera carga RX contiene
  solo la lectura por funcion y la preparacion de tablas privadas. Exigir
  correspondencia entre funciones, RID, contadores y mascaras. Marcar la
  lectura desconocida sin deducir drenaje ni aislamiento.
- Inicializar y releer las 4608 DTE sin derechos, verificar limites y
  desplazamientos y dejarlas RO/NX al parar. Prohibido publicar sus bases,
  alterar ACS, BME o FLR y activar DMA o interrupciones. Cualquier fallo
  bloquea el uso del grupo. Una rama compartida sin aislamiento comprobado
  queda denegada aunque pertenezcan al mismo usuario todos sus servicios.
- Verificar el rechazo en QEMU y comprobar en otro puerto exclusivo la
  pagina autorizada, IRQ, retirada y fallo de recibo. Separar esa evidencia
  de la lectura fisica y del presupuesto de la sonda.

### Cuarentena del grupo sintetico en Q35

- [quarantine](Dispositivos/CUARENTENA-PCI.md) solo en Q35 desechable con marca de
  laboratorio, cinco miembros sinteticos, sin passthrough ni hotplug.
  Prohibida su instalacion. Mantener separada la compilacion FENCE y
  comprobar que los ELF fisicos siguen sin escrituras de configuracion.
- La unidad de retirada incluye puerto y todos sus hijos. Sin aislamiento
  demostrado, prohibir delegar un miembro a Ring 3, reutilizar marcos,
  armar IRQ o activar DMA. Un FLR anunciado no cambia la decision.
- Comprobar identidad, permisos, pendientes y estado del grupo completo
  antes del cierre. Solo se permite escribir Command de 16 bits a 0400h y
  un pulso de Bridge Control de 16 bits en el puerto virtual validado.
  Confirmar por lectura y por traza independiente. Un fallo es terminal,
  sin reintento ni restauracion de permisos. Cotejar BAR0 y la retirada
  de la ventana temporal antes de aceptar el estado final.
- La fase de exito exige cinco miembros cerrados y un reset observado
  por el banco. Ningun resultado habilita reset del bus fisico. No usar
  la excepcion de 176 KiB ni introducir el ensayo en el ELF unificado.

### Sonda Ryzen en QEMU

- Ensayo historico de [ryzen_probe](CPU/RYZEN.md) limitado al banco anterior. Dos cargas
  ELF, una RX y otra RW/NX. Todo el codigo cuenta como critico. Los
  148 KiB incluyen el inventario, la pila y la BSS. No acumular con
  servicios ni transferir el limite al perfil unificado o a metal.
- Fijar huellas de captura y dependencias, revisar las escrituras, los
  saltos y las dos cargas. La unica salida es el testigo en 0xe9.
  Sin STI, llamadas, activacion de unidad, escritura PCI o concesiones.
- Rechazar una captura distinta, un RID ambiguo, ciclos de puentes,
  fuentes sin pareja, indices fuera del intervalo y desbordamientos.
  Validar por memoria fisica cada base y cada DTE. Conservar las ramas
  completas hasta disponer de evidencia de aislamiento.
- Una ruta _PRT candidata no acredita el pin PCI, la entrada del IOAPIC
  ni la entrega del vector. Los recursos de Windows no asignan GSI.
  Antes de usar el dominio, validar EFR vivo, cobertura de RID y alias,
  aislamiento de la ruta, retirada y remapeo de interrupciones.

### Perfil de servicios Q35

- El [perfil services](Ring3/SERVICIOS.md) exige cinco cargas ELF. Verificar
  critico RX, datos RW/NX, entrega Rust R/NX, IDT R/NX y auxiliar RX.
  Reproducir las dos compilaciones y cotejar las 256 puertas, sitios,
  destinos, permisos, clientes y variantes con el manifiesto.
- Conceder la fabrica medida solo al gestor. Admitir dos instancias
  de la plantilla verificada, una palabra por canal y una respuesta
  por peticion. Validar token completo, dueno, derechos y generacion.
  Retirar al agotar la generacion. Prohibir herencia y delegacion.
- Reservar dos pares de marcos de RAM util. Publicar solo el mapa activo,
  con IF=0 durante los relevos y recarga de CR3 antes de volver. Retirar
  las hojas antes de limpiar pila, prestamo y FX. Probar doble baja,
  rechazo de la pagina retirada y progreso del vecino.
- El perfil no concede DMA. El borrado por CPU nunca sustituye al
  drenaje de un dispositivo. Prohibir trasladar su evidencia al perfil
  de entrada o activar estas ventanas Q35 en metal.

### Variante unified de input_bridge

- Aplicar el [contrato unificado](Arquitectura/UNIFICADO.md). Solo en Q35 con el
  mismo puente y las mismas cuatro paginas de DTE. El limite de datos
  de 68 KiB incluye las tres paginas extra de DTE. Ninguna otra funcion
  puede usarlas. La reserva de 30 paginas incluye 11 de usuario.
- Comprobar la extension completa antes de escribir tablas. La RX
  auxiliar ocupa el marco 29. Los marcos 25 a 28 pertenecen a servicios
  de CPU. Prohibir referencias desde la PT de E/S. Verificar durante
  ambos turnos las tres vistas de usuario, NX, RO y ausencia de BAR.
- Declarar el uso de RBP y RBX como bases de estado tras guardar el
  original del cliente. El primer KiB de la reserva BSP contiene solo
  FX inicial y FX del gestor. Mantener disjuntos ambos marcos de
  interrupcion, el retorno del gestor y la entrada del trabajador.
- Resolver el slot y generacion completos. Un INVOKE del gestor puede
  tener una sola respuesta en curso. Rechazar al trabajador que use el
  token USB o el del vecino. Limitar el turno a 50 ms con el reloj del
  perfil. Restaurar al gestor tras error y conservar al vecino.
- En la baja individual invalidar la vista antes de limpiar el par.
  Al cerrar USB retirar tambien los prestamos. Verificar el borrado
  completo, la nueva generacion, el diario de entrada y el recibo AMD-Vi.
  Probar las dos capturas y repetir las cargas de cuatro semillas.
  La marca K sin framebuffer es exclusiva de esta variante de banco.

### Perfil AMD MP experimental

- Solo [amd_mp](CPU/AMD-MP.md), [amd_master](CPU/MASTER-SMP.md),
  [amd_local](CPU/SMP-LOCAL.md), [amd_pair](Ring3/SMP-RUST.md) y las sondas
  [02](Metal/SONDA-AP.md) y [03](Metal/SONDA-IPI.md) usan MP.
  Prohibirlo en el perfil v1. Mantener los limites de USB y los
  presupuestos de cada perfil. Solo amd_pair admite dos instancias
  Rust simultaneas en CPL3 dentro del banco SMP.
- Validar segun el perfil exacto. Limitar la entrega a doce LAPIC unicos
  y a un BSP presente. Nunca deducir hermanos del orden de MADT. Rechazar
  nodos, firmas, capacidades o recuentos incompatibles. Guardar aparte
  la evidencia de CPUID del anfitrion y la hoja virtual del emulador.
- Publicar la entrada de cada AP una vez, con escritura alineada de 64
  bits. Una pagina privada por ejecutor para pila y resultado. Mantener
  los puestos y las paginas del cargador hasta la parada. Prohibir
  comenzar otra ronda o reciclar memoria tras un plazo agotado.
- Solo amd_local y amd_pair admiten xAPIC 48 y HPET 49 en MP.
  La retirada por NMI pertenece a amd_local. Ninguno admite DMA.
  Prohibir CPL3 y canales en amd_mp, amd_master y amd_local. Exigir
  por CPU IDT, TSS, pilas de excepcion, estado extendido y temporizador,
  mas coherencia de TLB y pruebas de revocacion antes de integrar SMP.

### MASTER del Ryzen 5 5600X

- El BSP debe ser LAPIC 0. Contrastar firma 00A20F12h y topologia por
  ejecutor antes del primer trabajo. Un solo kernel NASM, sin autoridad
  especial de usuario. Los once AP deben anunciarse antes del reparto.
- Un escritor por buzon y uno por acuse. Publicar la generacion, la
  cantidad de trabajadores y la posicion con una escritura alineada
  de 32 bits en WB. Rechazar generacion inesperada, posicion ajena,
  cambio de ancho o trabajo durante reserva. Publicar el acuse despues
  del resultado. No sobrescribir el buzon hasta completar la barrera.
- Ocho rondas como maximo, sin desbordar la generacion. Comprobar cada
  suma y cuenta antes de confirmar la ronda. Un fallo impide la siguiente
  ronda. En parada conservar las paginas y los prestamos. PAUSE con cota
  solo para el ensayo, HLT terminal. Exigir reposo por evento en servicios.
- Prohibir comandos GPU, punteros de juego y decisiones sobre fotogramas
  en esta ruta. La futura telemetria de Ring 3 usara un handle revocable
  de solo lectura y datos filtrados. QMP solo observa el banco.
- Conservar el limite de 56 KiB de datos y contar todo RX como critico.
  Antes de pasar a servicios medir pilas, guardas y estado por CPU,
  y comprobar interrupciones, invalidaciones y retirada entre nucleos.

### Excepcion acotada para amd_local

- Solo Q35 TCG 6x2 en QEMU. Autorizados 64 KiB de datos, doce paginas
  para estado y pilas y cuatro tablas. Contar todo RX como critico.
  Mantener sin cambios los limites de amd_master y del perfil integrado.
- El BSP prepara la raiz antes de liberar los AP. Sin PCID, PGE ni LA57.
  Codigo RX, datos RW NX, xAPIC y HPET UC NX y ventana de lectura NX.
  Guardar un hueco sin mapear bajo cada alias de pila.
- Cargar GDT, TSS e IDT por CPU antes de abrir IF. Separar IST para
  fallos, doble fallo, IRQ y NMI. Cerrar ante #DF. Admitir IF solo en
  STI HLT CLI y en los dos bucles RX de prueba, con temporizador armado.
  Validar RIP, RSP, selectores, IF, DF e ISR. Cerrar IF en el marco de
  regreso de HLT para impedir otra entrega entre IRETQ y CLI.
- El BSP programa HPET2 a 5 ms solo en Q35 con MSI. Cada LAPIC mide
  su propia cuenta con divisor 16. Exigir muestra valida de 10 a menos
  de 100 ms, con un unico reintento. Rechazar fuera de 65000 a 100000
  cuentas por turno nominal de 1.25 ms. Contar rescates por separado.
  El HPET puede resolver una perdida desde 20 ms sin pendiente local.
  Nunca aplazar el inicio ni resolver dos veces el mismo turno.
- Por tarea, 15 registros, marco completo y FX de 512 B alineado a 16.
  Dos tareas CPL0 de confianza por CPU. Exigir testigos distintos,
  limites de pila y retorno a A con IF cerrado. Prohibir OSXSAVE,
  migracion, CPL3 o entrada de servicios por este perfil.
- Una sola PTE variable y un escritor. Exigir INVLPG y lectura de la
  etiqueta por cada participante antes del acuse. Al retirar exigir #PF
  local y doce confirmaciones. Un fallo bloquea el cierre. Nunca reciclar
  marcos en este ensayo, ni siquiera tras el ultimo acuse.
- Agotadas 64 esperas de retirada, solo BSP puede enviar una NMI
  dirigida al AP pendiente. Comprobar destino, orden 9 y acuse 8.
  LOCK BTS elige un unico responsable. Solo la invalidacion y el #PF
  observado permiten confirmar. Limitar la segunda espera a 512 pulsos.
  Ante otro bloqueo o NMI perdida, cerrar sin reutilizar recursos.

### Dos servicios en amd_pair y su variante amd_dispatch

- Autorizados 92 KiB solo en Q35 TCG para doce paginas de CPU y
  once tablas. Medir aparte una RX de Rust y dos pilas de usuario.
  Todo CR/MSR, entrada, marco, fallo y cambio de contexto permanece
  en la RX critica. En la RX auxiliar solo politica de canal y barreras.
- Exigir los doce puestos antes de lanzar. Solo LAPIC 2 y 4 entran
  en CPL3, con dos CR3, la misma RX inmutable y pilas privadas RW NX.
  Comprobar con QMP ambas ramas bajas mientras siguen vigentes.
  Prohibir MMIO, E/S, dispositivos, delegacion y migracion.
- Usar LSTAR fija por ejecutor. La pila supervisora precede a toda
  escritura en SYSCALL. En una IRQ tomar propietario desde IST3,
  nunca desde un GPR de usuario. Validar marco y plazo antes de volver.
  Separar FX, registros, pila y acuses. Cerrar ante un retorno invalido.
- Una palabra por sentido y generacion. Permitir 64 generaciones por
  sesion y 256 entradas por servicio en 500 ms. No renovar el plazo
  ni la cuota al cambiar de generacion. La entrada 257 causa retirada.
  Exigir handle completo, propietario, generacion y derechos exactos.
  Retirar cada token al leer. Prohibir cierre normal antes de la ultima
  lectura y prohibir el retorno al primer token. Cierre independiente.
- Dos celdas por emisor. Escribir palabra y sello antes de publicar.
  Para reutilizar la celda de g exigir la lectura de g+1 en el emisor,
  que demuestra que el par ya leyo g. Verificar la distancia entre
  publicaciones y lecturas, y el sello completo antes de entregar.
  Un sello incoherente detiene el perfil. Cero es un dato valido.
- La baja por fallo es terminal para esta pareja. Cancela las esperas
  pendientes y bloquea nuevas publicaciones una vez observada. Conservar
  la lectura ya concedida. Una IPI antigua solo obliga a revisar EVENT.
  Probar prefijos, cancelacion en plena tanda, agotamiento, reutilizacion,
  sellos antiguos, handles pasados y futuros, y cero bytes de las
  cuatro celdas tras la barrera. El reciclaje entre procesos solo se
  admite en la transicion acotada de amd_pair que sigue.
- Permitir una segunda pareja del mismo binario solo tras dos cierres
  normales con fase 3, 64 lecturas por servicio, ningun registro de WAIT
  ni baja pendientes, permisos retirados y doce recargas de CR3. Una
  cancelacion impide la reapertura. Exigir que las cuatro hojas sigan
  ausentes antes del remapeo y limpiar pilas, FX, marcos y buzones.
  Solo el BSP cambia la base de los dos tipos de handle. Rechazar
  permisos anteriores y futuros. Nunca reutilizar la primera base.
- Distinguir los acuses 1 y 2. Un acuse antiguo bloquea el borrado en
  la segunda barrera. Comprobar la memoria entre sesiones y con la
  segunda pareja en CPL3. Conservar el resumen de la primera en el BSP
  fuera de las paginas de usuario. Prohibir una tercera pareja, mezclas
  de binarios, inicio en placa o permisos de dispositivo en este ensayo.
- Registrar WAIT en WB alineada con una operacion atomica que conserve
  avisos previos. Releer antes de HLT y al despertar. Solo el receptor
  arbitra entre entrega, baja y vencimiento. Un aviso tardio no entrega
  datos. Verificar ambos sentidos, baja durante la entrega, token retirado,
  plazo cero, exceso de plazo y perdida conjunta de IPI y reloj local.
- En amd_pair la IPI fija 50 usa IST3. El destino es el otro
  LAPIC del par. Comprobar ICR antes de escribir y usar los relojes
  si esta ocupado. Validar RSP, RIP y registro de WAIT al volver de HLT.
  No renovar turno por IPI ni ampliar la sesion por un despertar. El
  reloj HPET del banco sigue siendo obligatorio.
- Cortar concesiones y PTE antes del acuse. Exigir recarga de CR3
  por los doce ejecutores antes de borrar pilas o buzones. Si falta
  una confirmacion, retener las paginas y bloquear la sesion siguiente.
  Este perfil no da permiso para arrancar en metal ni para activar USB.
- Si llega un vector 48 antes de 100000 cuentas de HPET, admitir solo
  EOI con acuse de recarga 1, servicio inactivo y contador local vivo.
  Conservar ARMED, inicio y plazo. Rechazar cualquier otro pulso local
  prematuro. Probar la entrega pendiente durante la baja con IF cerrado.
- En [amd_dispatch](Ring3/MASTER-RUST.md) usar las mismas paginas y cuotas
  de amd_pair. En la entrada a Rust, RDX indica apertura 2 o 3 y RCX
  indica LAPIC 2 o 4. Ninguno autoriza operaciones. Conservar los dos
  handles en RDI y RSI y validar en cada uso. Prohibir interpretar
  un lote en NASM. Rust valida rol, orden, resultado y fin. Un fallo
  impide aceptar la pareja incluso si su vecino ya termino.

### Persistencia acotada en la variante amd_resident de amd_dispatch

- Solo Q35 TCG y dos procesos. Mismos 94208 B, paginas, relojes y dos
  puertas que amd_dispatch. El [contrato de guardianes](GUARDIANES.md)
  rige las escrituras y los presupuestos. En esta variante se sustituyen
  solo las cuotas de sesion y la politica de recuperacion siguientes.
- 256 intercambios por apertura y 800 entradas por servicio, 500 ms en
  total. Nunca prorrogar el plazo. El ultimo token es 0x1ff00 mas el
  puesto y la epoca. El cierre empieza en 0x20000 mas puesto y epoca.
  Exigir rechazo del canal y del cierre de la apertura anterior.
- INVOKE 4 sobre el canal, con RDX cero, solo cancela al titular en
  fase de envio. No recibe identificador ajeno. Cancelar es terminal
  para el solicitante. El par recibe baja, pierde el canal y conserva
  solo cierre. Su trabajo parcial no se contabiliza como lote completo.
- Una segunda concesion exige doce recargas completas y corte de ambos
  dominios. Aceptar dos cierres normales o una retirada por cancelacion
  o #PF de CPL3 y un cierre del par en fase 4. El BSP coteja acuses,
  contador del emisor, eventos, ausencia de permisos y tipo de retirada.
  Dos fallos, cuota vencida, #UD o protocolo incompleto impiden recuperar.
- No borrar ante un acuse ausente o viejo. No reanudar el RIP que fallo.
  Tras limpiar las dos pilas, las celdas y el estado privado, comprobar
  las hojas ausentes y expedir nuevos handles. Prohibir tercera apertura.
  La imagen de la [prueba](Ring3/RESIDENTE.md) no se entrega a metal.

### SONDA 04 de servicios Rust en el Ryzen

- [ryzen_rust](Metal/SONDA-RUST.md) tiene autorizados 94208 B de datos
  exclusivamente en QEMU y la placa Ryzen de referencia. Contar aparte
  una pagina RX de Rust y dos pilas privadas. La autorizacion no se
  extiende al binario amd_pair ni a amd_dispatch ni a la imagen unificada.
- Reutilizar el contrato de amd_dispatch para dos parejas sucesivas.
  Preservar directorio MP validado, doce puestos, dos CR3 y dos puertas.
  Exigir MADT coherente, GAS de HPET en la ventana admitida, imagen
  completa en memoria de tipo 6 y ventanas UC sin RAM solapada.
  Solo el BSP puede restaurar el mapa prestado para el panel final.
- Sin comparadores HPET activos ni modo legado. Permitir solo habilitar
  el contador general y medir su avance. Verificar periodo entre 1 y
  100 ns y revision distinta de cero. La revision 04B admite HPET de
  32 y 64 bits. Leer exclusivamente los 32 bajos del contador. Registrar
  los ID de ACPI y MMIO por separado y el paso del BSP. Acotar la prueba
  inicial a 65536 intentos. Exigir delta de 1 a 2^31-1 al abrir y en IRQ.
  Comparar duraciones sin signo modulo 2^32 desde el inicio de WAIT
  (25000000 cuentas como maximo) o del servicio (50000000). Prohibido
  ordenar instantes absolutos alrededor del desborde. Este contrato
  solo cubre intervalos menores que una vuelta. Probar cruce y caducidad
  en QEMU antes de publicar. No suponer la frecuencia Q35.
  No habilitar MSI del HPET. Un pulso local antes del alta de cada CPU.
- Demorar el LAPIC 2 hasta el bloqueo del 4 o baja de este. Solo sumar
  recibos si el vector 50 llega al HLT de WAIT con registro vigente.
  Sin recibo del 4 en ambas aperturas prohibir exito aunque el reloj
  haya permitido consumir todos los mensajes. Cotejar cuatro resultados,
  papeles, llamadas y doce acuses finales. Sin PCI, USB ni concesiones DMA.
- La prueba es terminal. Conservar el perfil de metal como pendiente
  hasta cotejar foto y medio. No extrapolar la prueba de la SONDA 03.

### SONDA 05 de cancelacion y recuperacion en Ryzen

- La [05](Metal/SONDA-05.md) tiene autorizadas las mismas 23 paginas de
  datos de Ring 0 y tres separadas de usuario en QEMU y en el Ryzen de
  referencia. Exigir el perfil de placa y sus guardianes. No instalar
  amd_resident de Q35. Sin concesiones de pantalla a CPL3, USB ni DMA.
- Conservar el reloj modular y los acuses de la 04B. Aplicar los limites
  de la variante residente. El actor A cancela despues de 32 intercambios
  con INVOKE 4 del canal vigente y dato cero. B acepta la baja y cierra.
  Un fallo de pagina impide reabrir en este perfil, incluso en QEMU.
- Conservar historial de la primera pareja y borrar tambien los recibos
  IPI de la sesion antes de remapear. Exigir rechazo de los dos handles
  anteriores en cada instancia, dos sumas completas de 64 bits, roles,
  771 llamadas y 256 lecturas por servicio en la segunda pareja.
  Sin baja explicita, recibos de WAIT en B en ambas sesiones, doce
  recargas o cierre completo, no declarar exito. Nunca una tercera pareja.
- La prueba de escritorio del anfitrion no usa direcciones de la placa.
  La futura entrega de pantalla exige un contrato propio de prestamo,
  revocacion, coste y aislamiento. No convertir el puntero GOP en handle.

### Escritorio en preparacion

- [desktop_tile](Ring3/ESCRITORIO.md) es un cliente alternativo de
  amd_resident en Q35. Mismas 23 paginas de datos y tres de usuario.
  No sumar autorizaciones entre perfiles. El unico cambio permitido en
  el codigo del supervisor enlazado es el inmediato del limite RIP del
  cliente. Normalizarlo y comparar los hashes de todos los modulos.
- Prohibir punteros de video, saltos indirectos y escrituras fuera de
  los locales autorizados en este cliente. Contar los dos rechazos por
  instancia. Cancelar deja cero como resultado. Una trama incompleta
  no concede derechos de presentacion.
- El borrador de Rust solo tiene validez local. Para publicar en hardware
  faltan la retirada de permisos, los acuses de TLB y la prueba de que
  un escritor antiguo pierde acceso antes de reasignar paginas.

### Prestamo de RAM en Q35

- [desktop_surface](Ring3/SUPERFICIE.md) reutiliza las 23 paginas del
  supervisor residente sin ampliar su presupuesto. Medir por separado
  las cuatro paginas unicas de usuario. Solo QEMU. Prohibir AMD_BOARD,
  GOP, MMIO de dispositivos para el cliente y cualquier concesion DMA.
- Dentro del banco SMP solo este perfil admite operaciones 5, 6 y 7 con
  INVOKE, handle dedicado vigente y dato cero. Dos generaciones por
  apertura. Limitar las escrituras a 1024 dwords de la pagina de dibujo
  y locales de pila verificados. Prohibir punteros suministrados por IPC.
- Un escritor o un lector a la vez. Ambos NX. Invalidar la traduccion
  del escritor antes de publicar el sello. Cortar PTE y clave al retirar.
  Exigir doce recargas y dos hojas ausentes antes de borrar y reasignar.
  Ante un acuse ausente o atrasado detener sin reciclaje.
- Rechazar el perfil si el enlace cambia los destinos de limpieza, el
  orden de retirada, el paso del bucle Rust o el marco de 96 B. Repetir
  el fallo de escritura tras el cierre y la comparacion con el PNG.

### Secuencia acotada de pantalla en QEMU

- [desktop_display](Ring3/ESCRITORIO-QEMU.md) solo admite el BSP del
  banco Q35. Contar todo el supervisor como critico. Prohibir AP, USB,
  DMA y uso en placa. No ampliar la ABI residente ni su presupuesto.
- Solo INVOKE con concesion de un turno, origen, pila, resultado y
  operacion exactos. Admitir dibujo 6, recepcion 7, exposicion 8 y baja 4.
  Retirar el mapeo y recargar CR3 antes de cambiar de rol. Limpiar
  la pila en cada turno y el bloque antes de cada escritor.
- El productor solo recibe el bloque RW NX. El receptor recibe el bloque
  R NX y cuadro RW NX. Los datos no son ejecutables. Validar los dos
  destinos de frame_list en NASM y los sitios enlazados con Capstone.
- Tras 950 turnos, conceder al mismo cliente hasta 64 turnos privados
  de exposicion con pagina y cuadro RW NX. Retirar ambos antes de cada
  copia de 480000 pixeles al prestamo del supervisor. Ninguna direccion,
  longitud o destino de copia procede del cliente. Exigir handle nuevo.
- Desmontar video antes de esperar. Solo el retorno de la interrupcion
  en CS 8 con RIP exacto tras STI/HLT puede renovar el plazo. El plazo
  vencido en CPL3 es terminal. Un error deja el ultimo cuadro publicado
  y borra las reservas privadas. Verificar las tablas, borrado, caducidad,
  cuadros intermedios y destino. Ningun color o efecto pertenece a NASM.

### Escritorio USB directo

- [live](Ring3/ESCRITORIO-USB.md) deriva de input_pair solo en Q35 TCG
  sin puente. Conservar dos clientes, 23 marcos, 56 KiB de datos del
  supervisor y una sola hoja DMA. No transferir el permiso a unified.
- Reutilizar la entrada sin marcador y comprobar los 23 marcos antes de
  escribir tablas. FX del lector en BSP + 512, inicializado antes de CR3.
  La PT supervisora reserva hojas 32 a 500 para video UC RW NX. Exigir
  framebuffer unico de tipo 7, base alineada, formato y tamano comprobados
  sin solapamiento con RAM, BAR ni otras ventanas.
- Solo el lector activo puede usar INVOKE 8 con RX + 4 de generacion
  vigente y canal abierto. El cierre retira ambos derechos. Prohibir
  direcciones y longitudes del cliente. Fila de 0 a 599 en 64 bits,
  origen 0x402040 y exactamente 400 qwords. El final 0x402cc0 queda
  bajo la pila. Comprobar la profundidad del ELF y el destino completo.
- El prestamo dura una llamada con IF y DF a cero. Regresar al cliente
  entre filas, mantener la cuota de reloj y WAIT entre cambios. Prohibir
  politica de teclas, escritorios, fuentes y colores en NASM.
- Exigir secuencia USB con desconexion, mas de 64 presentaciones y
  comparacion RGB del invitado. Rechazar pitch incorrecto, acceso de
  usuario a video o DMA y cualquier cambio no registrado de instrucciones.

## Prestamos de aplicaciones en Q35 directo

- [apps](Ring3/APLICACIONES.md) reserva 42 marcos antes de publicar CR3.
  Conservar 14 de datos del supervisor y dos de codigo. Medir por separado
  las 18 hojas privadas de usuario y la segunda hoja RX compartida.
  Verificar los limites antes de limpiar o usar la PT. Sin cambios a unified.
- Solo el gestor vivo abre un indice 0..8. Comparar el handle completo
  antes de operar. No reciclar una generacion agotada ni reiniciarla
  al cerrar la sesion. La respuesta requiere turno, plazo y token exactos.
- Desconectar el gestor al prestar una pila y una hoja RW/NX. Restaurar
  solo la hoja R/NX al volver. Recargar CR3 y separar FX en cada cambio.
  El mapa de reanudacion del gestor esta en RX y se verifica contra Rust.
- Revocar tambien en fallo o plazo. Desmapear y purgar antes de borrar
  8192 bytes. No borrar otro par ni la cuarentena USB. Al cerrar el canal
  retirar los nueve permisos y limpiar tras el retiro del dominio.
- Comprobar los dos mapas completos por QMP y ejecutar controles de plazo,
  acceso a DMA, respuesta ajena, video, rechazo de token y reutilizacion.
  Sin politica de teclado, pixel o ventana en Ring 0.

## 2. Escrituras y prestamos

Estas reglas usan ideas de ownership, prestamos y lifetimes de Rust.
El contrato identifica el dueno y la vigencia de cada region. NASM y
Capstone por si solos no prueban esos invariantes.

- Una region mutable tiene un solo dueno o un protocolo de sincronizacion
  explicito. Una vista compartida es de lectura. Un prestamo mutable
  exclusivo termina antes de ceder, desmapear o reutilizar la region.
  Un rango prestado por firmware o cargador tiene vigencia documentada.
- Antes de acceder, definir origen, base, longitud, alineacion, ancho y
  permisos. Comprobar suma y multiplicacion antes de formar el ultimo
  byte o el extremo exclusivo. Usar comparaciones con signo solo donde
  el contrato declare valores con signo. Si el dato viene de Ring 3,
  tratarlo como no confiable y comprobar el rango completo y su dominio.
- Toda escritura declara region, ancho, instruccion y sitio. Las
  instrucciones con escritura implicita incluyen `call`, `push`,
  operaciones de cadena y cambios de marco de CPU. Documentar DF y las
  cotas de contador para las cadenas. Un `lea` forma una direccion.
  Su resultado exige la misma revision de rango antes de usarlo.
- Inicializar antes de leer o publicar. Limpiar marcos antes de cederlos
  a Ring 3. Tras fallo, conservar el estado anterior o terminar el
  contexto con una recuperacion definida. Una operacion publica el
  estado final despues de validar todas sus precondiciones.
- Los registros de dispositivo exigen ancho, alineacion, volatilidad,
  orden y propiedad. Acceso atomico, barreras y DMA requieren pruebas
  especificas cuando se introduzcan. IRQ y un segundo nucleo cambian
  los invariantes de concurrencia. La base arranca con un BSP.

## 3. Control, registros y pila

- Cada rutina declara argumentos, resultado, clobbers, flags, registros
  preservados, requisitos de IRQ y profundidad maxima de pila. Para
  llamadas internas ordinarias, alinear RSP a 16 antes de `call`. La
  entrada del callee observa RSP modulo 16 igual a 8. Toda rutina deja DF
  limpio al cruzar una frontera. Ring 0 carece de red zone.
- Las pilas de arranque, usuario y excepcion tienen dueno, limites y
  contexto. La puerta privilegiada valida el marco y el retorno antes
  de continuar. Activar una guarda exige tablas propias y una prueba
  del acceso a la pagina de guarda.
- Usar destinos directos para la base. Todo salto y llamada apunta al
  inicio de una instruccion del modulo enlazado. Saltos indirectos,
  retorno de excepcion y retorno a usuario requieren perfiles propios
  con destinos y marcos validados antes de admitirse.
- Inicializar CR, MSR y tablas por estado conocido. Comprobar CPUID antes
  de activar una capacidad opcional. `sti` exige IDT, pila y ruta de
  fallos instaladas. Las instrucciones privilegiadas y las trampas
  deliberadas se declaran por sitio y bytes. `out 0xe9` pertenece al
  diagnostico del banco de arranque.
- En entrada Q35 exigir las [dos mascaras CPUID](Dispositivos/ENTRADA-IPC.md#cpu-admitida-y-camino-a-smp)
  antes del primer MSR. El perfil ordinario rechaza una segunda CPU en MADT.
  Solo la variante [parked](CPU/AMD-MP.md#perfil-integrado-parked) del puente
  Q35 admite doce LAPIC con firma 00A20F12h y fabricante AuthenticAMD.
  Exigir identificadores habilitados 0..11 sin repeticion, BSP 0, sin
  peticion MP, envio a los AP ni pilas de servicio adicionales. Rechazar
  otra bandera salvo cero en los registros inactivos. Comprobar en QMP
  los once AP antes y despues de la carga. Congelar el
  perfil de un BSP no permite habilitar SMP. Una ampliacion exige estado
  por CPU, coherencia de mapas y pruebas de carreras de revocacion e IPC.
- Las esperas, reintentos y recorridos tienen cota, plazo o una razon
  explicita para permanecer en `hlt`. Una excepcion prevista termina
  en un estado registrado. Las rutas de `#UD`, `#GP`, `#PF` y
  `#DF` declaran su marco, pila, codigo de error y politica de retorno.

## 4. Limites y evidencia

| Recurso | Tope |
|---|---:|
| Codigo total Ring 0 | 8,192 B |
| Datos mapeados de Ring 0, incluidas pilas, tablas y BSS | 57,344 B |
| Datos de amd_pair y variantes amd_dispatch y amd_resident con dos dominios Rust en QEMU | 94,208 B |
| Datos solo en amd_local para temporizador, excepciones y TLB en QEMU | 65,536 B |
| Datos solo en ryzen_ipi para SONDA 03 en QEMU y Ryzen de referencia | 65,536 B |
| Datos solo en ryzen_rust (04) y ryzen_recovery (05) en QEMU y Ryzen de referencia | 94,208 B |
| Datos solo en input_bridge Q35 y variantes unified y parked con un puerto, incluidas cuatro paginas DTE | 69,632 B |
| Datos solo en usb_b para preparar DTE privadas sin publicarlas | 180,224 B |
| Datos solo en usb13 Q35 con reserva DTE para el Ryzen 5 5600X cotejado | 200,704 B |
| Referencia historica ryzen_probe, sin autorizacion para nuevos perfiles | 151,552 B |
| Modulo normal | 2,048 B |
| Entrada | 512 B |
| Subconjunto critico al congelar entrada, tablas, CR/MSR y transiciones | 4,096 B dentro del total |

El [semaforo y coste por modulo](SEMAFOROS.md) es obligatorio. El limite
de 1000 lineas se aplica por defecto a cada fuente, incluidas herramientas.
Solo se admite una excepcion por ruta exacta con justificacion y evidencia.
No existe un segundo limite de lineas para esa excepcion. Siguen vigentes
todos los limites binarios, permisos y controles de recursos.
En [usb13](Metal/SONDA-13.md) el crecimiento autorizado se limita a 35
paginas de DTE sobre usb12. Exigir 14 RID de las dos ramas cotejadas,
ocho segmentos modelados y 36 paginas en total para la tabla. Solo la
primera pagina se publica en Q35. La segmentacion fisica sigue pendiente.
La excepcion no autoriza otro modelo ni otra imagen.
La reserva ordinaria incluye los 12 KiB bajo autoridad de AMD-Vi en Q35.
La excepcion autorizada para input_bridge suma 12 KiB exclusivamente
para cubrir los RID hasta 511. En esa imagen la cola sigue en 15, las
DTE en 16 a 19, la PT de E/S en 20 y la pila del lector en 23.
En la sonda USB aislada el marco 14 cambia de pila a cola. En el perfil
integrado de bus raiz el marco 15 es exclusivo de la cola y el 20 pertenece a la
pila del lector. No sumar un marco dos veces. El driver Rust
y la pagina que el dispositivo puede escribir se cobran a Ring 3.

La prueba de herramienta plana `halt` queda fuera de la imagen UEFI.
El ensamblado y el enlace deben reproducir bytes. El verificador comprueba
los bytes del ELF final y su huella. El caso adverso prueba la propiedad
que se quiere proteger. Host, QEMU y metal registran sus resultados con
la identidad del artefacto y el alcance de la prueba.

| Regla aplicada hoy | Control |
|---|---|
| Cierre de includes | NASM emite `-MD`. El verificador compara las rutas observadas con el manifiesto y guarda las huellas de fuentes y guion de enlace. |
| Destinos de control | Capstone verifica comienzos de instruccion y las transiciones entre entrada, memoria, CPU, excepciones y ABI. Se cotejan las dieciseis continuaciones de SYSCALL. |
| Escrituras declaradas | El manifiesto enumera los sitios y anchos para pilas, marcador, tablas, marcos de excepcion y retorno, contextos, reloj, concesiones y diario. Las escrituras sin contrato se rechazan. |
| Instrucciones especiales | Se cotejan sitio y encoding completo. Un cambio de puerto en `out` exige cambiar el contrato. |
| Presupuesto y W^X | El ELF pasa por el verificador, incluido un caso RWX rechazado. |
| Arranque y diagnostico | QEMU observa CPL0, GDTR, IDTR, selector de puerta y coincidencia entre los marcos #UD, #GP, #PF y #DF y el diario. Se observan las dos pilas de usuario por direccion fisica. Sin framebuffer, el banco observa la ruta de parada temprana. |

En el perfil USB aislado se comprueba ademas el ELF de cuatro segmentos,
el driver Rust, las tablas iniciales, la secuencia AMD-Vi, los MMIO y el
handle de arranque. La concesion USB es exclusiva. La puerta WAIT comprueba el token, RSP
y continuacion fija. Solo STI seguido de HLT admite IRQ10. El vector 42
usa IST3 y vuelve a CLI. El cierre de la concesion es terminal.
Sin inventario de plataforma e invalidacion demostrada queda prohibido
dar acceso DMA en hardware fisico o reutilizar el marco.

La siguiente ampliacion del verificador debe modelar la semantica nueva
antes de autorizar mas instrucciones. El contrato actual verifica forma,
identidad y efectos declarados de esta imagen. La prueba de inicio no
acredita todos los estados de memoria, aliasing, concurrencia ni metal.

[Mapa del kernel](../kernel/README.md) y [orden de construccion](Arquitectura/RING0.md).

### Admision de servicios independientes

Aplicar el [orden de maduracion](../REFERENCE.es.md#camino-al-congelado)
y el [contrato propuesto de IPC](Ring3/IPC.md) cuando se incorpore un canal.
Estas condiciones se verifican por perfil antes de ampliar la ABI.

- Declarar extremos, escritor de cada dato, capacidad, plazo, cuota,
  ruta de cancelacion y punto de entrega. Una ruta optimizada comprueba
  la misma autoridad que la ruta de referencia. Prohibir la transferencia
  implicita de derechos en mensajes y el trabajo sin cota por solicitud.
- Probar que un fallo recuperable de usuario retira solo los recursos
  afectados y deja avanzar al resto. Revocar antes de reciclar, resolver
  esperas una sola vez y limpiar estado antes de admitir otra instancia.
- Medir conjuntamente marcos, IRQ, tiempo y concesiones de los servicios
  que deban coexistir. Dos pruebas con mapas excluyentes no acreditan
  integracion. Comparar latencia, rendimiento, progreso y coste con los
  mismos controles activos. Registrar por separado QEMU y metal.

### Inventario y canal de entrada Q35

- Antes de CR3 validar la entrega del cargador, los rangos completos,
  longitudes, sumas y unicidad de MADT, HPET e IVRS. Acotar recorridos
  y pila. Rechazar datos ausentes, ambiguos o incompatibles. Prohibir
  volver a las bases, funciones PCI o IRQ del banco USB aislado.
- Cruzar MADT con el BSP y la linea PCI, HPET con su identidad e IVRS
  con la capacidad PCI de AMD-Vi. Comprobar ancho fisico y separacion
  de ventanas respecto a RAM, tablas y otras ventanas antes de usarlas.
  Reservar IOAPIC sin concederlo. Un solo RID debe determinar selector
  de xHCI, DTE e invalidacion. Prohibir truncarlo para que quepa.
- En el perfil de bus raiz, examinar tipo de cabecera y clase de toda
  funcion presente antes de seleccionar un controlador por modelo.
  Rechazar puentes aunque esten vacios y comprobar un segundo xHCI
  de otro fabricante. La ausencia de soporte para buses secundarios
  obliga a rechazar una topologia mixta antes de activar el dominio.
- Solo en input_bridge aceptar una ruta Q35 de un salto con un unico
  xHCI en 01:00.0. Recorrer todas las funciones de ambos buses. Ante
  otra funcion secundaria, otro puerto, alias o discrepancia de rango,
  BAR o INTx, parar antes de programar AMD-Vi. Prohibir pasar al perfil
  raiz como alternativa. No deducir aislamiento fisico de esta topologia.
- Exigir selector del puerto y rango 256..511 en ambos IVHD. Inicializar
  las 512 DTE sin permisos. Abrir solo el RID completo autorizado. Verificar
  la tabla entera, la longitud publicada, los marcos y la invalidacion con
  QMP y trazas, tambien al sustituir el driver. Ver [inventario](Metal/INVENTARIO-ACPI.md).
- Una limpieza agrupada exige en el ELF base, direccion de avance,
  ancho, cuenta y limite exactos. Comprobar que retirar el canal deja
  fuera sus contadores y retirar las hojas USB conserva la pila del
  lector. Al compactar ramas de fallo verificar su destino final.
- Repetir el mismo ELF con xHCI y AMD-Vi reubicados. Contrastar mapa
  y traza con el [inventario](Metal/INVENTARIO-ACPI.md). Ante rechazo del
  inventario exigir cero activaciones y traducciones de dominio.

- El buzon distingue ocupacion y valor. Validar selector, contexto,
  generacion, extremo y operacion antes de acceder a los datos. Un envio
  rechazado conserva la palabra anterior. Todo error limpia RDX.
- Resolver una espera suspendida una sola vez. La retirada precede al
  vencimiento y el vencimiento a la entrega. Una palabra tardia sigue
  disponible al reintentar. El cierre invalida los dos extremos y el permiso
  de cancelar. Exigir handle propio de control y numero de espera vigente.
  La consulta no consume el numero. Rechazar repeticion, permiso de envio
  solo y generacion anterior. En el limite exacto gana el plazo.
- En el BSP de entrada usar la mediana de tres muestras y comprobar
  la hora HPET al resolver. El vector local 49 reparte turnos. El 48
  rescata la perdida de la alarma. Los vectores 41 a 43 admiten solo la linea
  seleccionada en el PIC. Verificar su bit en ISR.
  Permitir IF en CPL0 solo en las dos ventanas STI, HLT, CLI verificadas.
  Comprobar TSS, IST3, ISR, propietarios y las dos trayectorias de retorno.
- Cada interrupcion de turno desde CPL3 comprueba selector, flags, pila
  e inicio de instruccion en el texto enlazado del dueno. Conservar
  15 registros, marco y FX al ceder. Rechazar bit de retorno ausente.
  Un relevo por IRQ conserva la cuota. Probar ambas direcciones con el
  reloj local y tambien con el vector local silenciado.
- En el canal de entrada se admiten dos esperas concurrentes, una de
  recepcion y otra de espacio. Cada una dispone de 50 ms HPET. Comprobar
  el limite de espacio al consumir y al interrumpir al lector. Resolver
  una sola vez. El vencimiento de tx conserva la palabra aceptada.
  Probar solapamiento, igualdad, vencimiento, reintento y cierre.
- Cobrar al emisor hasta 64 envios aceptados por tanda. Reponer solo
  al entrar una instancia o tras despertar del dispositivo por reloj o
  IRQ. Consultar o ceder no renueva credito. Probar rechazos consecutivos
  sin modificar datos y entrega tras reposicion. No asignar por mensaje.
- Recuperar al emisor si el lector espera, si tiene un marco de IRQ
  validado o si aun no se inicio. Comprobar dueno y tipo de marco antes
  del retorno. Nunca convertir una IRQ en WAIT. Conservar pila, FX y
  cuota al restaurar el lector. Exigir CPL3 o cuota agotada en el
  contexto identificado. Un marco invalido bloquea el reinicio.
  Cortar IRQ, bus master, MMIO y traducciones. Confirmar la retirada
  antes de reanudar al lector. El buzon sin consumir se descarta y
  contabiliza una vez. El lector libera las entradas en Rust.
- Al perder el lector usar el mismo cupo de reinicio que el emisor.
  Exigir primera generacion abierta, dueno lector, una epoca anterior
  y ninguna recepcion pendiente. Descartar ambos contextos. Tras retirar
  el dominio, limpiar pila y FX del lector, entregar solo RX nuevo y
  volver por la entrada verificada. Rust debe rechazar el permiso
  anterior y marcar una sesion sin teclas ni botones heredados. Probar
  excepcion, bloqueo y cierre terminal en la segunda baja. Conservar
  epocas y contadores del kernel aunque se pierda el diario del cliente.
- Verificar en [el informe de entrada](../Reports/input.json) la suma
  de entregas y descartes frente a envios, y la suma de resultados
  frente a esperas armadas. Contar por separado un cierre terminal
  sin instancia a la que devolver el resultado. Rechazar saldo residual
  tras la retirada. Repetir `python -B -m tools input_review` con el ELF.
- Para el [reset del perfil de entrada](Dispositivos/ENTRADA-IPC.md#retirada-y-recuperacion)
  conceder solo BAR[0] con PCI Command 0x402, pila y texto limpios
  de estado anterior. Prohibir DMA, envio, cancelacion y cesion de
  autoridad. Limitar el reset a 16 turnos observados. Exigir INVOKE
  de un solo uso, comprobar transporte detenido y listo desde Ring 0
  y conservar en cuarentena el primer marco. Ante un fallo en esa fase
  cerrar sin publicar el segundo marco. Limpiar pila y FX en ambos
  cambios de fase. Al agotar la segunda generacion cerrar sin reciclar.
- Antes del permiso de reset y tras el recibo 64 verificar el selector
  original, la capacidad PCIe y Transactions Pending a cero. Una lectura
  incompatible obliga a cerrar sin nueva concesion y sin sondeo infinito.
  No deducir drenaje de escrituras fisicas de ese bit ni de QEMU.
- Contrastar por QMP el mapa restringido y el rechazo de acceso a DMA.
  Exigir silencio en la traza de traducciones entre invalidaciones.
  Repetir carga con varias semillas y comprobar el marco retirado,
  el progreso del lector y la contabilidad al volver al reposo.
- En entrada integrada exigir por lote un recibo AMD-Vi unico de
  64 bits en memoria supervisora y la cabeza exacta de la cola. Usar
  cuatro lotes sin vuelta, limite de 4096 lecturas y cero llamadas
  de usuario para confirmar. Un fallo fuerza retirada terminal sin
  usar de nuevo la cola ni reciclar buffers. Probar Store ausente
  y dato anterior durante baja, reapertura y cierre final. Exigir
  permisos, hojas de usuario y hoja de E/S a cero en las cuatro
  paradas. El recibo emulado no acredita drenaje en metal.
- Exigir `python -B -m tools input_bench` ademas del banco general
  para este perfil. Comparar recursos al volver al reposo, comprobar
  la traza de traducciones y ensayar la retirada con IRQ silenciada.

## 5. Criterio de congelado

En unified 0.1 y su variante de navegacion, exigir el [control binario](../tools/services/abi_lock.py)
ademas del manifiesto. Verificar ambas entradas SYSCALL, las siete formas
del cliente y los 8164 bytes NASM. Solo normalizar el fin RX del lector
y siete desplazamientos PCI tras comprobar cada valor contra el mapa
reconstruido. No actualizar la referencia mediante registro de resultados.
Otra semantica exige nueva version, presupuesto y casos adversos. El
bloqueo de cambios accidentales conserva el estado qemu.

Aplicar la [linea de llegada v0.1 a v1.0](Arquitectura/CIERRE-V1.md).
La [declaracion de recursos](Dispositivos/DRIVERS-RING3.md) nunca se
interpreta en NASM. Prohibir privilegios por nombre, operacion generica
de escritura y delegacion implicita. Exigir pruebas de concesion acotada,
denegacion y retirada. El cierre de 0.1 es exclusivo del banco QEMU.

El objetivo es mantener estable la frontera que permite desarrollar el
escritorio y sus drivers sin tener que modificar Ring 0 por cada servicio.
Cada cambio privilegiado debe identificar al consumidor, el coste y el
fallo que evita. Se congela un perfil reproducible y su ABI exacto.

1. **Autoridad.** La puerta valida el selector completo y resuelve tokens
   en una tabla supervisora acotada. Comprobar dueno, objeto y derecho.
   Probar cero, propietario ajeno, operacion indebida y revocacion.
   Antes de reciclar un slot, demostrar que la generacion anterior falla.
   No entregar direcciones internas en registros de retorno.
2. **Tiempo.** Declarar unidad, cota, fuente, orden y condiciones de
   progreso. Una senal tardia no gana a un plazo vencido. Para admitir
   servicios independientes, probar tambien el emisor que deja de cooperar
   y el despertar mediante interrupcion sin perdida de eventos.
3. **Contextos.** Reservar marcos de retorno disjuntos y comprobar su
   profundidad en el ELF. Publicar la pila de usuario antes del retorno.
   Documentar estado extendido y demostrar que un fallo de un cliente
   deja avanzar al otro sin exponer registros o permisos anteriores.
4. **Entrada.** Probar retirada de MMIO, IRQ y DMA antes de reutilizar
   memoria. Exigir teclado y mouse consumidos en CPL3 y reinicio del
   servicio con liberacion de teclas y botones. La topologia QEMU y las
   pruebas sinteticas del decodificador son evidencias parciales.
5. **Identidad.** Ejecutar `python -B tools/checkpoint.py` y conservar
   las huellas del NASM, cliente, ELF y variantes. Repetir en Ryzen
   con un registro fisico identificable por caso. Una marca inicial de
   framebuffer solo demuestra que se alcanzo esa instruccion. Registrar
   por separado observacion fisica, huellas leidas despues del arranque
   y estado interno comprobado por el monitor virtual. La evidencia de
   una imagen anterior no se hereda al cambiar los archivos de arranque.
6. **Cierre.** Revisar los resultados anteriores y registrar el commit,
   perfil, ABI, limites y evidencia metal juntos. Si cambia una huella,
   repetir las pruebas afectadas antes de volver a congelar.

El banco actual cubre un BSP, dos contextos y el temporizador PIT de Q35.
El receptor A y las rutas de kernel mantienen IF=0. Solo B recibe IF=1
mientras A espera. La IDT debe contener el vector 32 DPL0 con IST3 antes
de habilitar IRQ0. La salida reconoce la interrupcion y enmascara la fuente
al resolver la espera. La prueba exige el marco real de CPL3 y el RIP en
el bucle de B. El codigo de la puerta debe borrar los registros temporales.
Para [fallos del emisor](../kernel/fault/CONTRACT.md), separar el vector
solicitado del observado. Comprobar entrega, error, diario, marco de
retorno y progreso del receptor. Un UD2 de control no acredita el
vector que debio ocurrir antes. Conservar evidencia por acelerador.
El perfil FX admite x87/MMX/SSE2 con dos areas distintas de 512 bytes y
rechaza OSXSAVE activo. Admitir otro perfil exige medir su estado.
`--record` actualiza evidencia host y QEMU. La promocion a metal y el
congelado quedan fuera de ese comando.


## Perfil de diagnostico visual

La regla de prioridad 20/80 concentra el trabajo en los mecanismos cuyo
fallo compromete todo el sistema. No asigna porcentajes de rendimiento.
Antes de aceptar un componente, justificar que operacion privilegiada
necesita el cliente, que pierde si se retira, cuanto cuesta y que caso
adverso lo bloquea. Un componente de observacion solo entra en la imagen
de prueba y se contabiliza aunque su ruta nunca se ejecute.

1. Una entrada de firmware y un destino de diagnostico. No anadir espera
   de seleccion ni dependencias del fabricante de GPU. Mantener aparte
   el tiempo del firmware, el del cargador, el observado desde QEMU y los
   intervalos TSC. Si un tramo no se mide, declararlo desconocido.
2. El [contrato visual](../kernel/manifest.json) fija la base normal,
   los dos fragmentos NASM, las dependencias, el ELF resultante, la
   configuracion, los destinos y las escrituras. Cualquier cambio del
   mapa requiere revisar los offsets y repetir el banco. Prohibido
   acumular los dos perfiles o cobrar dos veces el mismo intervalo.
3. Cobrar por separado bytes RX, estado privado, pila maxima, paginas
   prestadas y bytes escritos. Retener solo una franja supervisora RW/NX
   en el diagnostico terminal. Antes de reutilizar el mapa en un servicio
   persistente se exigira retirada verificable. No entregar la franja a
   CPL3 ni publicar direcciones de firmware como handles.
4. La [prueba visual](Arquitectura/ARRANQUE-UEFI.md#ocho-marcas) requiere un control
   negativo. Una marca indica que se alcanzo un punto concreto. No
   acredita IRQ, DMA, aislamiento general ni tiempos de hardware.
   Conservar el perfil Q35 fuera del equipo fisico.
5. HOST, CASA, adaptadores Rust, C y C++, formatos de ejecutable y
   compatibilidad de PROTON-X permanecen en Ring 3. Necesitar una API
   nueva en una aplicacion no otorga derechos al HOST. Mantener WAIT e
   INVOKE con handles por objeto, propietario, generacion y derechos.


## Regla de reloj para el perfil de plataforma

- Las unidades de referencia, el divisor, el ancho del contador y la
  ventana admitida se declaran en el [contrato de plataforma](Arquitectura/PLATAFORMA.md#temporizador-local).
  No deducir ciclos de CPU, vatios ni tiempo de hardware fisico del
  proceso de QEMU. Rechazar muestras fuera de rango antes de dividir.
- Una IRQ comunica un despertar. Solo el reloj de referencia acredita
  el vencimiento. Conservar el inicio, comprobar avance y limitar los
  rearmes. Separar el contador de entregas al cliente del contador de
  interrupciones. Una alarma solo se resuelve una vez.
- Cancelar exige un derecho vigente. Retirarlo antes de detener la fuente
  y comprobar remanente, pendientes y parada antes de publicar exito.
  Una cancelacion tardia bloquea la reutilizacion en esta sonda. Una
  generacion anterior no puede consumir la espera siguiente.
- En el BSP, comprobar el estado con IF=0 y exigir STI, HLT, CLI
  contiguos en el ELF. Validar IST3 y el RIP exacto de reanudacion.
  Distinguir reposo interrumpible de parada terminal. Probar cuenta
  cero, interrupcion temprana, cancelacion tardia y token equivocado.
  El limite del monitor externo no cubre una IRQ perdida en metal.
- Antes de dormir exigir otra fuente de tiempo armada, con vector distinto
  y plazo que no se prolongue en cada rearme. Un rescate en calibracion
  descarta la muestra y permite un reintento. Si tambien falla, cerrar
  ambas fuentes sin publicar frecuencia. Verificar en QEMU la perdida
  de la IRQ inicial, del reintento y de la espera. Denegar sin MSI.

## Regla de dos espacios fijos en plataforma

- BSP unico, IF=0 durante el cambio y sin PCID ni paginas globales. Cambiar la PT de usuario
  bajo un PD supervisor, recargar CR3 antes de ceder y repetir al volver.
  Solo RX es comun. Prohibir alias de pilas y prestamos entre clientes.
- Guardar el marco, registros y FX de A. Limpiar registros y FX antes de B.
  Validar al dueno con el token todavia vivo. Nunca elegirlo desde CPL3.
- Solo el fallo previsto de B en IST1 permite retirarlo y restaurar A.
  Verificar propietario, marco, direccion, error y derecho intacto.
  Otro fallo detiene la sonda. No reciclar marcos sin limpieza ni prometer
  continuidad general o SMP a partir de esta prueba.
- Exigir en QEMU ambas PT fisicas, denegacion de un token vivo, proteccion
  de RX y del kernel, pila y XMM0 restaurados, y progreso de A tras B.

## Regla de preempcion en plataforma

- IF=1 en CPL3 solo durante los turnos y la espera con B2 verificados. En CPL0
  mantener IF=0 salvo el reposo declarado. Comprobar que FMASK retire
  IF y DF y que una puerta de interrupcion apunte a IST3. No cambiar
  de contexto dentro de una operacion del kernel.
- El turno consume la cuenta calibrada dividida por 16. Usar el vector
  226, respaldo 208 y contadores separados de los de WAIT. Desarmar y
  comprobar pendientes antes del EOI. No conceder tiempo por identidad.
- Aceptar solo marcos CPL3 con selectores, flags, RSP y RIP de su ventana.
  Contrastar los inicios de instruccion con el binario Rust. Guardar los
  quince registros, el marco completo y FX. Estado de usuario fuera de
  la pila del kernel al volver. La PT activa debe coincidir con el dueno.
- Solo reutilizar el segundo espacio desconectado, sin concesiones,
  limpiando la pila completa y retirando el alias temporal antes de
  publicar la PT. No llevar datos de prueba a una instancia nueva.
- Sin nuevas paginas. Medir estado cargado y sin carga, verificar el
  extremo contra la pagina y comprobar el limite de 128 cambios. Agotar
  el cupo detiene el perfil sin credito de WAIT. Probar tambien la perdida
  del vector 226 y el progreso de A frente a un bucle sin syscalls.
- Las mutaciones de los turnos se aplican a un operando inmediato
  identificado por instruccion y modulo en el ELF. Rechazar coincidencias
  ambiguas. Nunca distribuir las variantes de control.

## Regla de WAIT con otro cliente listo

- Retirar primero el derecho, armar los relojes y preservar la epoca de
  inicio. La espera solo cede una vez el procesador. La ruta de rearme
  no vuelve a ejecutar una instancia retirada.
- Validar por separado el fallo de usuario por IST1 y la interrupcion por
  IST3. Exigir dueno, pila, selectores, RIP y fuente segun el caso. Guardar
  el motivo antes de reconstruir el retorno. Restaurar PT, CR3, registros
  preservados y FX de A. El fallo de B2 no es una cancelacion ni un evento.
- Comparar en QEMU el fallo, el bucle sin llamadas y el mismo bucle con
  IRQ local perdida. Exigir una sola entrega y una sola cancelacion previa.
  El uso de R15 para inducir el fallo se limita a la sonda de plataforma.
  No atribuir estos resultados a un servicio USB ni a un proceso arbitrario.
