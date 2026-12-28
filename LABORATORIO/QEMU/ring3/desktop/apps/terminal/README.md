# Terminal nativo BMO / REDZ

Estado: QEMU, no metal. Cliente Rust sin std en CPL3. No importa un
shell de Linux: adapta el aspecto de un terminal oscuro, con la fuente
JetBrains Mono de 14 px del catalogo fijado, con suavizado de cuatro niveles,
paleta grafito y separadores por comando completado. Usa el ABI existente
de teclado y video.
El nucleo integrado no crece. F4 da foco; Escape lo retira.
Enter ejecuta; Ctrl+A, cursor, borrado y seleccion son locales.

Comandos exactos: redz ver, redz estado, redz permitir youtube,
redz bloquear youtube, ayuda, limpiar. El analizador y la reduccion de
autorizacion se comparten con REDZ/console, sin red ni ruta real en
este perfil. La etiqueta de propietario es de laboratorio; no es una
credencial de sesion. Permitir solo deja pendiente la ruta remota.
Deniega youtube.com.evil y no transmite datos.

Prueba: python -B -m tools.desktop.terminal_live
El nuevo banco guarda cada prueba en build/host/terminal-proof-*/, sin
sobrescribir el recibo historico. Consultar la
[puerta de maduracion](../../../../Doc/Mantenimiento/CARRIL-ESCRITORIO.md).
Dos enlaces iguales, verificador binario, sin NIC, tres comandos
por USB QMP y captura real de 800x600. Reports/redz-terminal-live.json
registra recibos, hashes y presupuestos; coteja el indicador de politica
y las rayas de los comandos ejecutados en los pixeles de cada captura. No es evidencia de metal
ni de conexion a YouTube. No se instala automaticamente.

Referencias visuales: perfiles de Terminal de macOS
(https://support.apple.com/guide/terminal/profiles-change-terminal-windows-trml107/mac)
y marcas de comandos de iTerm2
(https://iterm2.com/documentation-shell-integration.html).
El titulo centrado y marcas de resultado son propios de BMO, no dependen
de macOS, iTerm2 ni de un shell POSIX. Se cotejan los pixeles de las marcas.

## Cabina REDZ

redz red expone que este perfil no posee NIC y no puede abrir red.
redz permisos enumera el destino registrado: youtube; otros denegados.
redz verificar informa que relay y TLS no se han verificado.
redz revocar retira la autorizacion y cambia la epoca si habia permiso.
Las consultas no modifican la epoca ni conceden una ruta.
El indicador de cabecera y los recibos QMP exponen el estado real local.
No hay lectura de credenciales, cookies, cuerpos ni datos privados.
El banco realiza ocho comandos, incluye rechazo, reapertura y revocacion.
La consola HOST tambien imprime contadores y epoca. No presenta como
validado lo que solo es un permiso local. Otros origenes y el puente IPC
real siguen pendientes; no confundir esta cabina con un firewall del HOST.
