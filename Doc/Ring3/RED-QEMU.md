# RED MAESTRO / HTTP + REDZ ejecutados en CPL3 QEMU

Estado **QEMU**, banco independiente sin NIC, sin DMA, sin IRQ de red,
sin sockets del invitado, sin discos fisicos y sin instalacion. No
constituye el cierre de 0.2/0.3, ni un servidor HTTP en metal. No prueba
aislamiento entre servicios reales, TLS, HTTP/2 o HTTP/3 completos.

El [motor Rust HTTP](../../ring3/network/http/README.md) y el
[lenguaje REDZ](../../REDZ/README.md) se compilan desde fuentes fijadas
para x86_64-unknown-none. En el invitado el [cliente Rust](../../ring3/network/http/guest/probe.rs)
compila una solicitud REDZ, usa un techo independiente de prueba,
codifica y verifica la politica, abre una sesion y admite la peticion
sintetica `GET /health`. El manejador genera una respuesta HTTP 200 OK
y se vuelve a analizar. No solicita ningun recurso de dispositivo.
El contexto, techo y reloj son fixtures locales, no autenticacion real.

El banco reutiliza exclusivamente el [supervisor de usuario del ensayo Doom](../../kernel/doom_guest/boot.asm)
con sus limites y enlazador medidos, sin editarlo. Su quinta carga
de solo lectura contiene un byte de modo sintetico (no un juego/WAD).
El stub [entrada](../../ring3/network/http/guest/entry.asm) valida
el rango fijo y largo antes de cargar ese byte; llama a Rust y guarda
el resultado en una palabra RW/NX del cliente. Termina por UD2 previsto.
El supervisor registra CS y RIP; QMP lee las tablas y el testigo.
No entra Rust al CORE, no cambia gate INVOKE/WAIT ni el medio fisico.

## Resultados

[Informe QEMU](../../Reports/red-guest.json) con huellas por fuente,
dos compilaciones de segmentos de usuario identicas y cinco casos.
Se repitio el banco completo con exactamente las mismas huellas.

| Caso | Testigo hex | Resultado |
|---|---:|---|
| red-run | 013F | Seis controles del motor dentro de CPL3 |
| red-repeat | 013F | Imagen, salida y tablas identicas |
| red-denied | 0200 | Techo deny-all impide admitir declaracion |
| red-version | 0300 | Version REDZ alterada denegada |
| red-unknown | 0400 | Modo sintetico desconocido rechazado |

Bits del 013F: 1 respuesta valida, 2 identidad externa denegada,
4 entrada truncada rechazada, 8 sesion invalidada tras error,
16 ruta diferente denegada, 32 ticket anterior rechazado tras revocacion.
Los cinco terminan KUT, CS=0x23, RIP=0x400023, 27 hojas de usuario.
Se verifican todos los PTE del banco, ramas PD, guardas y ausencia de
alias usuario en mapeos supervisor. Comparar no solo con salida textual.
La prueba ejecuta una unica tarea Rust y no mide red ni latencia fisica.

| Partida | Bytes / paginas |
|---|---:|
| RX supervisor de laboratorio preexistente | 791 |
| RX usuario | 29.125 B / 8 paginas |
| R/NX constantes | 3.640 B / 1 pagina |
| RW/NX datos | 80 B / 1 pagina |
| Pila usuario RW/NX | 65.536 B / 16 paginas |
| Fixture R/NX | 1 B / 1 pagina |
| Tablas de usuario del banco reutilizado | 48 paginas |
| CORE integrado nuevo | 0 B |

Las 48 tablas del banco Doom son un coste del laboratorio, no una
propuesta de cuota permanente. No se apropia de la excepcion de otro
perfil para el CORE; no instalar esta imagen.

## Reproduccion

```powershell
python -B -m tools red_guest
python -B -m tools red_guest --review
```

El comando crea ESPs desechables en build/host, usa Q35 de una CPU,
quita AMD-Vi/xHCI/USB del banco anterior y fuerza `-nic none`. QMP usa
loopback exclusivamente como canal del anfitrion de pruebas. No es una
conexion HTTP al invitado. No abrir ventana de Brave ni publicar puertos.

## Siguiente prueba visual: Brave

Avance: el [transporte RED](../../ring3/network/transport/README.md)
ya ejecuta TCP/IPv4, ARP y REDZ en CPL3 QEMU sobre Ethernet en memoria.
La NIC VirtIO moderna aparece en el inventario QMP de un hub cerrado;
no hay aun driver ni trafico por el dispositivo. Los pasos siguientes
son el driver y su frontera de DMA/IRQ, no una interfaz simulada.

El objetivo es que Brave del HOST abra una pagina **simple** servida
realmente por Rust + REDZ en BMO QEMU, no una captura simulada, no un
server Python de HOST haciendose pasar por BMO.

1. Inventario y contrato de una NIC virtual emulada en QEMU desechable.
   Driver Ring 3, buffers y DMA confinados, retirada y controles
   negativos: comprobar primero sin Internet ni acceso a LAN.
2. Ethernet/IP y transporte TCP con buffers y reensamblaje acotados;
   escuchar solo el servicio de prueba autorizado por el registro local.
   Mantener control de sesiones, backpressure, cierre y revocacion.
3. Configurar una red virtual cerrada con un unico acceso de HOST,
   ligado exclusivamente a loopback (sin forwarding de LAN/Internet),
   no exponer administracion. Verificar desde cliente HTTP de HOST.
4. Abrir Brave (con aviso previo) a la URL local comprobada y mostrar
   una pagina estatica minima: titulo BMO / RED MAESTRO, estado del
   servicio, test de permiso REDZ y respuesta Rust. Capturar la pagina
   real y cotejar peticiones con los testigos del invitado.
5. Prueba externa solo cuando DNS, TCP/IP, TLS autenticado, validacion
   de certificados, reloj y politica de salida esten implementados y
   verificados. Abrir Google o Brave hacia Internet no es lo mismo que
   una solicitud local de laboratorio.

Ninguna etapa permite usar un proxy HOST que haga el HTTP del invitado
ni afirmar acceso real si solo se ejecuta un parser.
