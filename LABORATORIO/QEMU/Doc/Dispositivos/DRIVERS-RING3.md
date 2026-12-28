# Drivers de ORQUESTADOR

Ring 0 reserva presupuesto para mecanismos de autoridad compartidos.
El espacio de codigo, pilas, colas y buffers propios de cada driver
pertenece a su proceso de Ring 3 y se carga segun su perfil. El numero
de drivers aumenta el estado de los servicios, con cuotas por proceso
y por dispositivo. El codigo del nucleo solo cambia si falta un mecanismo
privilegiado reusable.

| Recurso | Mecanismo privilegiado | Responsabilidad de Ring 3 |
|---|---|---|
| Dispositivo | Concesion con identidad, propietario, derechos y generacion. | Enumeracion y seleccion de candidatos bajo una politica de servicio. |
| Registros MMIO | Mapear solo el rango concedido, con permisos y tipo de memoria definidos. Retirar el mapeo al revocar. | Protocolo, anchos de E/S, colas, estados y reintentos del dispositivo. |
| Interrupcion | Asociar la fuente a una capacidad de evento. Confirmar o enmascarar en el controlador de interrupciones segun contrato. | Esperar por `WAIT` y atender o reconocer el evento segun el dispositivo. |
| DMA | Aislar un dominio comprobado, fijar buffers y validar direccion, longitud y vida de la concesion. | Construir descriptores y hacer transferencias dentro del dominio. |
| Retirada | Desactivar la fuente, invalidar accesos y confirmar que el dispositivo ya no alcanza los buffers antes de reutilizarlos. | Terminar la sesion y liberar sus estructuras. |

Para DMA directo se requiere aislamiento comprobado con la granularidad
que ofrece el equipo. Si la maquina no puede aislar esa concesion, el
perfil directo se rechaza. Lo mismo vale para rangos de E/S mas amplios
que el permiso del driver. El nucleo mantiene la autoridad aunque el
driver termine sin cooperar.

El ABI sigue teniendo dos puertas, `WAIT = 0` e `INVOKE = 1`. Recursos
y derechos se expresan como capacidades. Audio, video, GPU y otros
protocolos usan servicios de Ring 3 y agregan perfiles sin reservar
codigo especial en Ring 0. El HOST registra los recursos solicitados,
el presupuesto y las dependencias del servicio antes de cargarlo.

Para introducir un mecanismo nuevo hay que mostrar que un primer servicio
lo necesita, medir cuantos bytes y reservas agrega, y probar concesion,
denegacion y retirada. Empezar con una fuente emulada, un driver CPL3 y
otro contexto sin derechos. GPU o audio fisicos llegan cuando sus recursos
tengan ese contrato. Este plan esta en diseno.

La [frontera de drivers del BMO-X2 original](../../../BMO-X2/contracts/DRIVER-SERVICES.md)
es la referencia para capacidades, revocacion y entrega de eventos.

## Contrato v0.1 del driver

[Linea de llegada](../Arquitectura/CIERRE-V1.md). Una interfaz comun
permite describir recursos en Ring 3. Ninguna declaracion cambia por si
misma las tablas de hardware. Esta version solo admite el perfil medido
`unified` en QEMU. El perfil virtual de canal es una prueba del formato
en el anfitrion. No existe carga dinamica de nuevos drivers.

### Admision antes del arranque

1. El autor entrega el [JSON del driver](../../ring3/drivers/xhci/contract.json)
   con version, perfil, SHA-256 de driver.bin y recursos. Sin direcciones
   fisicas, punteros, handles, comandos de fabricante ni privilegios.
2. El [HOST Rust](../../tools/host/src/driver.rs) lee como maximo 4097 B
   para rechazar entradas de mas de 4096 B. Acepta de una a ocho clases
   por contrato segun la oferta. Compara con una lista independiente del
   paquete. El orden es libre. Cada clase debe aparecer exactamente una vez.
   Campos desconocidos, duplicados, version, hash o cuotas distintos
   fallan. Con una imagen fija, pedir menos tambien falla para no entregar
   mas autoridad de la declarada.
3. El [banco](../../tools/services/unified_bench.py) ensambla dos veces,
   valida los bytes y sitios con el manifiesto y compara longitud y huella
   del driver con la declaracion mediante el HOST antes de lanzar unified.
   `check-driver` aislado solo revisa datos contra el manifiesto local.
   Una coincidencia no instala el paquete ni demuestra su procedencia.
4. NASM resuelve la autoridad durante la ejecucion. El driver recibe solo
   las ventanas de su contexto. Las hojas de CPU y AMD-Vi delimitan las
   lecturas y escrituras directas. No hay syscall por registro ni
   operacion libre para fabricar mapeos, cambiar RID o elegir vector.

| Clase | Oferta fija de unified | Denegacion o retirada |
|---|---|---|
| device | Un xHCI en rama exclusiva Q35 | Rechazar grupo compartido o RID fuera de cobertura antes de DMA |
| memory | Dos paginas RX y pila privada RW NX | Retirar traducciones y estado al cambiar de contexto |
| mmio | Tres paginas BAR RW UC NX durante servicio | Gestor y trabajadores carecen de esa vista |
| irq | Una fuente INTx. WAIT del dispositivo con operacion y dato cero | Enmascarar al salir de la espera. Un pulso de reloj no acredita IRQ |
| dma | Una pagina activa y otra de reserva. IOVA 0x1000 y dominio AMD-Vi | Cuarentena de la primera. Sin recibo vigente no hay reapertura |
| channel | Buzon de una palabra, 64 creditos por intervalo y permiso de cancelacion separado | Rechazar buzon lleno, cuota agotada o ticket viejo |
| timer | Espera por espacio hasta 50 ms | La igualdad pertenece al plazo. No reenviar una palabra ya aceptada |
| reset | Un reinicio de sesion. Solo la primera pagina BAR, sin DMA | Exigir PCI sin pendientes y estado detenido antes de reabrir |

### Uso y baja

La [biblioteca Rust](../../ring3/drivers/contract.rs) separa Interrupt,
Publisher, Cancellation y Reset. Cada valor ocupa un u64. Los numeros
concretos de slot los conoce el adaptador del perfil. El cliente puede
saltar la biblioteca, por lo que se conservan pruebas con argumentos
crudos contra [la puerta NASM](../../kernel/input/gate.inc).

| Tipo | Selector y operacion | Dato |
|---|---|---|
| Interrupt.wait | WAIT 0 | Cero |
| Publisher.send | INVOKE 1 | Una palabra |
| Publisher.space | WAIT 0 consulta o WAIT 1 bloqueante | Cero |
| Cancellation.pending | WAIT 2 | Cero. Devuelve ticket vigente |
| Cancellation.cancel | INVOKE 2 | Ticket exacto |
| Reset.finish | INVOKE 3 | Cero. Consume el valor Rust |

En la tabla el numero tras el nombre es **RSI**. RAX siempre es WAIT=0
o INVOKE=1. RDI contiene el handle completo y RDX el dato. Consultar
[entrada IPC](ENTRADA-IPC.md) para errores y estados. No mezclar clases
por coincidencia de numero. El handle de dispositivo solo autoriza su
espera en servicio. El reset es una fase independiente.

La sesion pasa de admision a servicio, retirada y, como maximo, una
reapertura. El [monitor](../../tools/input/input_dma.py) contrasta lotes
AMD-Vi, orden y recibos 32, 64, 96 y 128 de este banco. La falta de un
recibo deja el dominio detenido. Un nuevo servicio debe demostrar que
el anterior ya no alcanza los buffers. No basta un temporizador.

**Verde QEMU.** El [control de contratos](../../tools/services/driver_contract.py)
coteja entrega INTx con el caso silent, dos marcos DMA distintos al
reiniciar, baja, aislamiento y cuota. Comprueba cuatro errores de tipos
al compilar y ocho alteraciones de evidencia. El contrato cuesta cero
bytes adicionales en el ELF. La declaracion y su analisis viven en HOST.

**Amarillo.** Un segundo driver real requiere perfil, oferta, pruebas de
carga y retirada propias. No existe soporte general de MSI, MSI-X,
dispositivos compartidos o delegacion dinamica. **Rojo** para DMA fisico
y reutilizacion ante estado incierto.

## Teclado y mouse como primer perfil

La extension se carga como un proceso de Ring 3. Un servicio de
dispositivos autoriza su perfil, y Ring 0 hace cumplir una concesion
acotada y revocable. Rust, C y C++ pueden usar el mismo ABI cuando el
HOST admite el perfil del binario. El kernel conserva sus dos puertas
y cobra el coste de los mecanismos comunes dentro del presupuesto.

1. **Informes.** El [decodificador USB HID boot](../../ring3/drivers/usb-hid-boot/src/lib.rs)
   interpreta modificadores y usos del teclado, tres botones y movimiento
   relativo del mouse, con validacion de longitud y de valores. Recibe
   informes de interfaces ya configuradas en modo boot. El perfil ignora
   datos opcionales al final y las extensiones de botones del fabricante.
   [USB HID 1.11, apendice B](https://www.usb.org/sites/default/files/hid1_11.pdf#page=69).
2. **Aislamiento.** El primer cliente CPL3 debe acreditar memoria propia,
   una capacidad concedida, otra denegada y un fallo contenido. Despues
   el banco debe probar una notificacion por `WAIT` y rechazar la
   concesion anterior tras retirar o reiniciar el servicio.
3. **Transporte.** El perfil objetivo usa xHCI y USB HID. El controlador
   y el protocolo de teclado y mouse se implementan en Ring 3. Las
   operaciones privilegiadas acotan E/S, interrupciones y DMA. PS/2
   puede servir como otra sonda de emulador si se necesita una fuente
   sin DMA. Cada perfil se acredita por su propio transporte.
   [Dispositivos USB de QEMU](https://www.qemu.org/docs/master/system/devices/usb.html).
4. **Entrada.** El servicio de Ring 3 transforma los informes validados en
   eventos, asigna el foco y sintetiza liberaciones al desconectar. La
   prueba final exige pulsacion y liberacion, movimiento y boton, y
   desconexion de un dispositivo sin perder el otro.

El estado de entrada en Rust compara informes, elimina pulsaciones
duplicadas, conserva el ultimo estado valido tras un error y emite
liberaciones al desconectar cada dispositivo por separado. Las cinco
pruebas de host incluyen dos ciclos de conexion con el mismo estado.

El banco actual prueba el decodificador con informes sinteticos y
compila la biblioteca para `x86_64-unknown-none`. QEMU confirma desde el
monitor que ambos dispositivos estan conectados al xHCI emulado y que
los dieciocho casos conservan sus respectivas huellas con y sin USB. La
[sonda CPL3](../../kernel/abi/CONTRACT.md) incluye el mismo InputState en
la carga de usuario. B procesa dos ciclos de informes sinteticos.
Cada ciclo registra modificador, tecla, boton, desplazamiento, dos
liberaciones de teclado, otro desplazamiento y liberacion del boton.
El monitor coteja los 16 eventos a partir de 0x402300 en la pila de B
despues del vencimiento por IRQ. El [banco USB de Q35](USB-Q35.md)
comprueba ademas las transferencias xHCI, el rechazo fuera del dominio y
la retirada terminal. El servicio persistente ademas espera IRQ10, retira
cada slot de forma independiente y reconstruye el controlador tras fallo
de comando. El [perfil integrado](ENTRADA-IPC.md#retirada-y-recuperacion)
permite un reinicio si el lector espera, esta interrumpido o todavia
no ha arrancado.
Siguen abiertos el supervisor general y la entrega de hardware fisico.
[Evidencia del primer corte](../../Reports/ring3-input.json).

```powershell
cargo test --offline --locked --manifest-path ring3/drivers/usb-hid-boot/Cargo.toml --target-dir build/hid-boot
cargo build --offline --locked --release --target x86_64-unknown-none --manifest-path ring3/drivers/usb-hid-boot/Cargo.toml --target-dir build/hid-boot
python -B -m tools wake --efi build/limine/limine-binary/BOOTX64.EFI --usb-input
```
