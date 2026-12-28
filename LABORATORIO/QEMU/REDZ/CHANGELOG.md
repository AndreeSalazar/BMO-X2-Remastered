# REDZ / Registro de versiones de la suite

Version de suite independiente de BMO-X2_R, del formato binario REDZ v1
y de cada crate. No subir version por lineas de codigo: cada corte
registra motivo, cambios, pruebas, estado real y pendientes. Mantener
commits locales, evidencia y hashes; no promover QEMU como metal.
El estado de instalacion es separado; estos perfiles no se instalaron.

| Suite | Motivo y avance | Evidencia y limite |
|---|---|---|
| 0.1.0 | Base declarativa: deny-all, claves, cuotas y epocas | REDZ/README.md, Reports/redz-host.json, HOST |
| 0.2.0 | Separar datos, capas y rutas; sin fallback directo | b0c9b26, bbdbeea; capas/rutas HOST y QEMU; relay remoto real pendiente |
| 0.3.0 | Cabina terminal nativa Rust: comandos exactos, foco, historial | 3087d97, ea11eb9; QEMU sin NIC |
| 0.4.0 | Matriz 138 reglas y carril incremental fixed HTTP: cobrar antes de copiar | 0f584cc; 9 HOST, bench sintetico, HTTP2/3 TLS no completos |
| 0.4.1 | Ver/permitir/bloquear/verificar/revocar, visibilidad local | 5e700d1; 24 HOST, ocho comandos QEMU |
| 0.4.2 | Perfiles por origen y clase; bloquear CDN desconocido y auditar | 3c89c8c; seis HOST, tres CPL3 aislados; sin salida real |
| 0.5.0 | Contrato de control de una palabra: rol fuera del mensaje, secuencia, epoca, reply tipado | REDZ/control, seis HOST y tres CPL3 con endpoints sinteticos; IPC real aun pendiente |
| 0.5.1 | Visita temporal: una accion del propietario, perfil exacto, caducidad, cierre y reentrada con nueva epoca | REDZ/navigation, seis HOST, timer real HOST y tres CPL3 con tiempo sintetico; IPC real y limpieza de navegador pendientes |

## 0.5.0: motivo

Evitar que el cliente pueda escribir su identidad o fabricar un permiso
en el dato que envia. Un mensaje de ocho bytes cabe en el canal vigente
sin ampliar Ring 0. La autorizacion se verifica contra endpoint, rol,
slot y epoca; la respuesta del navegador no expone bitmap administrativo.
Estado: HOST/QEMU aislado, no metal. El receptor real de IPC debera
obtener la identidad del contexto autentico, nunca del word.

## Orden de maduracion pendiente

- 0.5.2: integrar protocolo y visita temporal entre dos contextos CPL3 con canal real,
  revocacion, fallo de servicio y auditoria en terminal.
- 0.6.x: head HTTP canonico antes de cuerpo, cuotas agregadas y chunks.
- 0.7.x: DNS y TLS 1.3 autenticado, rutas autorizadas y pruebas cerradas.
- 0.8.x: HTTP/2, HPACK, flujo y prioridades; despues QUIC HTTP/3/QPACK.
- 0.9.x: perfiles completos por aplicacion, cache y mediciones reales.
- 1.0: solo con evidencia de integracion estable y alcance documentado;
  no depende de que el calendario o el numero de commits avance.
