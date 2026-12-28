# Integracion PCI, DMA, drenaje e IRQ: fase 22

Decision del propietario 28 dic: cerrar diagnostico local CPU/SMT con las
sondas 20 y 21, y reunir los mecanismos PCI, DMA, drenaje e IRQ en una misma
imagen experimental. No promocionar el CORE 0.1; no instalar hasta aprobar
el candidato QEMU y revisar especificamente la plataforma Ryzen.

## Primer banco con un ELF

[Recibo integrado](../../Reports/integrated22.json), reconstruccion doble
usb16 con el mismo ELF y sus dos clientes sellados. 3 arranques Q35 con 12
vCPU: control normal KZ, cambio de ruta PCI KB!, acuse anterior K!. En los
tres, IRQ de dispositivo 0->2, y sigue 2 tras desconectar el dispositivo
virtual en parada. Enmascaramiento PIC 0 y 1, ISR cero; eventos xHCI,
traduccion AMD-Vi de 00:05.0 y elevacion de linea 10 correlacionados.
La traza exige IOVA 0x1000..1FFF en el unico marco autorizado, invalidacion
con recibo 64, cero traducciones despues de retirada y cero handles.
La rama B de Q35 se inventaria y permanece denegada; la ruta operativa es
el controlador directo virtual. No es IRQ GSI39 fisica. El control de
hotplug posterior se verifica por inventario QMP, no por un evento inventado.
Se rechazan nueve adulteraciones de evidencia en HOST. Coste Ring 0 0 B.

Los dos primeros intentos se detuvieron en predicados del verificador:
IRQ inicial cero era legitima antes de la desconexion; la traza xHCI
especifica INTx no se emitia y se exigio en su lugar correlacion del evento,
traduccion y linea PIC. El controlador ya detenido no publico evento de
puerto al desconectar; se coteja la desaparicion efectiva via QMP.
No se relajo el requisito de cero DMA/IRQ tras retirada. No se cuentan esos
intentos como aprobados.

## Criterios pendientes para el nuevo candidato, no negociables

- Arena externa DTE real (512 paginas, 65536 entradas de denegacion antes de
  concesion), verificar reserva, solape, direccion y contenido antes de
  publicar AMD-Vi. La sonda 19 aislada no basta. Mantener presupuesto RX.
- PCI: probar en un mismo ELF exclusion/propiedad de la rama completa y
  alias IVRS, con rama no aislada denegada. El BME heredado 108 y ACS sin
  acreditar del Ryzen impiden autorizar USB B con la evidencia actual.
- DMA: transferencia valida y acceso real fuera de rango rechazado en el
  mismo ELF; dominio independiente, BME desactivado, invalidacion con
  recibo propio, sin actividad ni reutilizacion tras baja. La prueba 22
  muestra retirada y ausencia de transacciones observadas, no drenaje
  fisico ni un intento fuera de IOVA real.
- IRQ: fuente validada, entrega, EOI, mascara, WAIT y silencio tras baja;
  Q35 aqui usa PIC, la placa requiere fuente/ruta de IOAPIC verificada.
- Integracion: doce CPU, casos normales y adversos, reinicio frio, huellas
  del mismo ELF; controlar caso sin arena, tabla truncada o alterada,
  identidades ajenas, falta de recibo, transaccion pendiente, linea ajena.

No instalar un ELF Q35 como si fuera un candidato de placa. El capitulo
[CIERRE-V1](CIERRE-V1.md) y sus seis bloqueos siguen intactos. El siguiente
paso es incorporar la arena real al perfil de laboratorio nuevo e intentar
DMA fuera de dominio mediante accion exclusivamente virtual; despues
validar el contrato del perfil fisico sin conceder hardware prematuramente.

Revisar: `python -B -m tools.input.integrated22 --review`.
Repetir el banco: `python -B -m tools.input.integrated22`.
