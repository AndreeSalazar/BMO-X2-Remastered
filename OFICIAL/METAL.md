# Sondas admitidas en OFICIAL METAL

Cada fila corresponde a su propio ELF, no a una imagen integrada.

| Perfil | Revision | Fuentes | Evidencia | Alcance |
|---|---|---:|---|---|
| usb14 | 0e8dd33 | 18 | [informe](../LABORATORIO/QEMU/Reports/metal-0e8dd33.json) | SONDA 14. Un arranque Ryzen, solo observacion. USB B bloqueado, cero concesiones DMA. |
| ryzen_revoke | 182a99e | 15 | [informe](../LABORATORIO/QEMU/Reports/metal-182a99e.json) | Un arranque Ryzen 5 5600X. Retirada de una ventana ECAM de supervisor en doce hilos. Sin servicio activo ni prueba de drenaje. |
| ryzen_retire | 377bee4 | 14 | [informe](../LABORATORIO/QEMU/Reports/metal-377bee4.json) | Un arranque del Ryzen 5 5600X. Retirada en raiz temporal. Sin USB, DMA, reciclaje ni servicios CPL3. |
| ryzen_rust | 4e53616 | 31 | [informe](../LABORATORIO/QEMU/Reports/metal-4e53616.json) | Un arranque de SONDA 04B en Ryzen 5 5600X. Sin DMA ni USB. Sin prueba de persistencia. |
| ryzen_survey | 5d0b3ae | 10 | [informe](../LABORATORIO/QEMU/Reports/metal-5d0b3ae.json) | Transcripcion de la foto del propietario. Un arranque BSP 01. Sin atestacion de AP, DMA o IRQ. |
| ryzen_branch | 65b8eb4 | 15 | [informe](../LABORATORIO/QEMU/Reports/metal-65b8eb4.json) | Un arranque del Ryzen 5 5600X. Retirada de supervisor e inventario. Sin concesion ni demostracion de aislamiento o drenaje. |
| ryzen_active | 839d0ab | 16 | [informe](../LABORATORIO/QEMU/Reports/metal-839d0ab.json) | Un arranque Ryzen 5 5600X. Dos tareas CPL3 de diagnostico del mismo dominio durante la retirada ECAM. Sin driver USB activo ni entrega fisica. |
| ryzen_route | 86baba7 | 15 | [informe](../LABORATORIO/QEMU/Reports/metal-86baba7.json) | Un arranque Ryzen 5 5600X. Retirada de pagina privada e inventario INTx. Sin entrega IRQ ni concesion DMA. |
| arena19 | c47a325 | 5 | [informe](../LABORATORIO/QEMU/Reports/metal-c47a325.json) | One owner-supplied photo of the independent loader reservation on the Ryzen. Not the integrated image or proof of DMA. |
| ryzen_ap | dd39524 | 11 | [informe](../LABORATORIO/QEMU/Reports/metal-dd39524.json) | Transcripcion de la foto del propietario. Un arranque MASTER + AP 02. La mascara previa a HLT no acredita consumo ni IPI. |
| usb_b | e007276 | 17 | [informe](../LABORATORIO/QEMU/Reports/metal-e007276.json) | Un arranque visual comunicado por el propietario. Transcripcion de la foto, sin atestacion ni actividad DMA o IRQ demostrada. |
| metal_probe | e8fa91a | 14 | [informe](../LABORATORIO/QEMU/Reports/metal-e8fa91a.json) | Un arranque visual comunicado por el propietario. Transcripcion de la foto, sin atestacion ni actividad DMA o IRQ demostrada. |
| ryzen_owner | f80698e | 15 | [informe](../LABORATORIO/QEMU/Reports/metal-f80698e.json) | Un arranque del Ryzen 5 5600X. Dos muestras estables sin pendientes observados. Sin prueba de drenaje ni control exclusivo. |
| ryzen_ipi | ff64e32 | 14 | [informe](../LABORATORIO/QEMU/Reports/metal-ff64e32.json) | Foto del propietario. Un arranque del Ryzen 5 5600X. Sin servicios CPL3 ni concesiones DMA. Sin medida de potencia. |

## No admitidas en OFICIAL

- metal-677ffd5: Arranque visual observado; manifiesto antiguo sin cierre completo de fuentes.
- metal-d23af90: Sonda 04 original rechazada; 04B es la evidencia positiva.
- metal18-observation: Foto original no materializada: falta huella de foto.
- active20: Solo QEMU; sin arranque fisico confirmado.
- unified: Solo QEMU; no hay integracion METAL del CORE con Ring 3.

Las fuentes de cada sonda se exportan desde el commit registrado, no desde el arbol de trabajo.
