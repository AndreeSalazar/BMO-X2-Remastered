# Brave HOST -> BMO QEMU / RED MAESTRO

Estado: **HTTP real desde un invitado BMO Q35 CPL3**. No es Brave nativo
en BMO ni Internet. El navegador instalado en Windows usa perfil
desechable headless. QEMU slirp restrict=on escucha exclusivamente
127.0.0.1:8080 -> 10.0.2.15:8080. No hay otro servidor HTTP en HOST,
TAP, puente LAN o ruta por defecto del invitado. No se usan credenciales
ni el perfil real de Brave.

## Camino verificado

Brave / cliente TCP HOST -> hostfwd local de QEMU -> NIC VirtIO-net ->
dos virtqueues reales -> Device Rust -> smoltcp IPv4/TCP -> LocalServer
Rust + REDZ -> dispositivo de salida. El [supervisor guardian](LIVE.md)
es exactamente el mismo que el laboratorio ARP, con AMD-Vi y las 14
paginas DMA. El cliente CPL3 vuelve a comprobar MAC, features y colas;
solo un socket local, sin heap, con buffers acotados. El puerto 8080
y el Host bmo.test:8080 son una ruta de laboratorio, no identidad
autenticada. Se cobra cada fragmento de TCP a REDZ antes de que HTTP
lo procese. No se publica la respuesta sin credito egress.

Los paquetes de control TCP de smoltcp (SYN/ACK/FIN, etc.) no son
bytes de respuesta HTTP. REDZ controla el servicio en esta prueba,
no todos los protocolos o todos los paquetes de la NIC. El reloj
RDTSC de TCG se aproxima a ms solo para el laboratorio y no constituye
un reloj de seguridad de BMO. El HOST tiene timeout independiente.
Se requieren reloj monotono real, identidad local confiable y
vigilancia de fallos DMA antes de ofrecer red externa.

## Pruebas verificadas

[Captura real Brave](../../../Reports/red-virtio-brave.png), [recibo](../../../Reports/red-virtio-brave.json).
Cuatro arranques separados, cada uno verifica CS 0x23, bytes exactos
de TCP reensamblados de PCAP, traducciones reales del RID 00:06.0
confines de arena, DTE y permisos, reset y BME off, 14 invalidaciones
y acuse 288. Retira ventanas DMA/MMIO CPU y comprueba que no
queden entradas DMA. Nada de esto toca CORE, EFI, A: o METAL.

| Caso | Entrada HTTP | Salida HTTP | Resultado |
|---|---:|---:|---|
| Brave permitido | 462 B, 4 fragmentos | 104 B | HTTP 200 |
| Brave egress 1 B | 462 B, 4 fragmentos | 0 B | ERR_EMPTY_RESPONSE |
| Cliente TCP fragmentado | 58 B, 6 fragmentos | 104 B | HTTP 200 |
| Ruta invalida fragmentada | 65 B, 6 fragmentos | 0 B | cierre |

La cuenta de tramas y traducciones puede variar por el cliente/tiempo.
Los bytes recibidos por Brave deben coincidir con los emitidos por la
NIC virtual invitada; la prueba usa la huella de la peticion y contenido
de salida exacto, no una respuesta fabricada por HOST. Cero faltas IOMMU
en las cuatro pruebas. Los resultados de tiempo/throughput no son de
hardware fisico.

## Reproducir

    python -B -m tools red_virtio_brave
    python -B -m tools red_virtio_brave --review
    python -B -m tools red_virtio_brave --socket --mode 1

Las opciones diagnosticas no crean un recibo nuevo. La primera
ejecucion normal guarda la captura y los cuatro casos; no sobrescribe
evidencia. Brave HOST y las dependencias previas deben estar disponibles.

## Siguiente: cliente de salida seguro

1. Aislar driver, servicio TCP y REDZ en autoridades distintas de Ring 3;
   dar identidades y reloj BMO verificables. Afinar backpressure, colas,
   timeouts, cierre por fallo IOMMU y concurrencia.
2. DNS: parser con limites, resolver controlado y cache acotada, sin
   confiar en respuestas DNS para otorgar permisos. Probar local.
3. TLS: biblioteca revisada Rust, validacion de cadena, hostname,
   vigencia y reloj; pruebas de certificado invalido y de truncado.
   No reinventar criptografia. REDZ autoriza conexiones/bytes,
   no ve contenido HTTPS cifrado sin cooperacion de endpoint.
4. Gateway de salida de laboratorio con destino y puerto explicitos,
   sin exponer LAN. Despues sitios HTTPS externos y pruebas Brave.
   Youtube necesita multiples origenes/CDN, DNS, TLS, codecs y HTTP2/3.
   No afirmar que funciona hasta verificarlo. El navegador nativo
   requiere ABI, bibliotecas, UI, sandbox, audio y otros servicios.

## HTTPS externo acotado
[Tunel REDZ con YouTube](../tunnel/README.md) comprueba TLS opaco real
via relay HOST de destino fijo. No equivale a red nativa general.
