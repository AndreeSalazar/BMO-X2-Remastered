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
