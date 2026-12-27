# RED MAESTRO: mapa de trabajo

Estado DISENO. No contiene ejecutables ni abre conexiones.
Contrato principal: [RED MAESTRO](../../Doc/Ring3/RED-MAESTRO.md).

| Ruta propuesta (aun no creada) | Dueno |
|---|---|
| contract/ | Esquema tipado, limites, identidad y recibos |
| link/ | Adaptadores NIC y Ethernet/IP |
| transport/ | TCP/UDP; QUIC separado |
| crypto/ | Adaptador TLS y custodia de claves |
| http/ | Adaptadores HTTP 1.1, 2 y 3 |
| policy/ | Admision y derechos especificos |
| bridge/ | IPC local, traduccion tipada sin autoridad remota |
| master/ | Colas, creditos y reparto de flujo |
| guardian/ | Observacion, revocacion y recuperacion |
| tests/ | Vectores sinteticos y pruebas de contrato HOST |

Empezar por RED-0 con contrato y parser puro; no inventar permisos de
red, numeros de INVOKE ni acceso al hardware. La carpeta no es miembro
Cargo hasta que exista un paquete con interfaz y pruebas independientes.
