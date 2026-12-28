# Ring 3 por responsabilidad

| Carpeta | Propietario del estado y dependencia | Prueba |
|---|---|---|
| [probes](probes) | Clientes minimos de ABI, permisos y tablas | [ABI](../Doc/ABI.md) |
| [input](input) | Puerta comun de WAIT e INVOKE y extremos de entrada | [IPC](../Doc/Ring3/IPC.md) |
| [drivers](drivers) | xHCI y decodificacion HID. Sin acceso general al equipo | [Informe integrado](../Reports/closure.json) |
| [services](services) | Coordinacion MASTER, mensajes y recuperacion | [Residente](../Doc/Ring3/RESIDENTE.md) |
| [network](network) | RED MAESTRO, propuesta de red Ring 3 | [Diseno](../Doc/Ring3/RED-MAESTRO.md); sin implementacion |
| [desktop](desktop) | Compositor en memoria y cliente de transporte independiente | [Escritorio](../Doc/Ring3/ESCRITORIO.md) |

## Que puede ejecutarse hoy

- En el anfitrion, [lib.rs](desktop/lib.rs) delega el paisaje a
  [skyline](desktop/render/skyline.rs), la tipografia a [typeface](desktop/render/typeface.rs)
  y la publicacion a [frame](desktop/render/frame.rs). Los buffers los aporta
  el banco. No se asigna memoria desde el compositor.
- En Q35, [transfer](desktop/surface/transfer.rs) usa [tile](desktop/surface/tile.rs)
  y la [puerta comun](input/call.rs) para cotejar una muestra entre dos
  procesos. El cliente reemplaza al de calculo en el mismo banco residente.
  El compositor completo y el controlador USB no se enlazan en esta imagen.
- En la variante [surface](desktop/surface/surface.rs) los servicios intercambian
  una pagina de RAM. El [dibujo regional](desktop/render/region.rs) se valida
  por separado en host. Ver [reglas y medidas](../Doc/Ring3/SUPERFICIE.md).
- En [display](desktop/qemu/display.rs), un BSP alterna productor y receptor
  para completar 475 bloques. La [intro](desktop/render/intro.rs) anima la
  misma superficie en 64 cuadros antes del reposo final.
  Ver [captura y medidas](../Doc/Ring3/ESCRITORIO-QEMU.md).
- En el Ryzen, la [04B](../Reports/metal-4e53616.json) confirma dos
  sesiones de calculo. La [05](../Doc/Metal/SONDA-05.md) espera su arranque.

## Orden de integracion

1. Mantener el canal para operaciones de control. Un mensaje por pixel
   solo sirve para poner a prueba el protocolo y sus limites.
2. Integrar la reutilizacion del bloque con los acuses de todos los
   nucleos en el perfil residente. Conservar el cuadro previo al cancelar.
3. Medir el coste de copias e invalidaciones en varias actualizaciones.
   Dormir en WAIT cuando no haya cambios.
4. Antes de trasladar al Ryzen verificar la 05. Conectar entrada fisica
   solo despues de validar aislamiento, drenaje DMA y entrega de IRQ.
