# REDZ / Capas de denegacion (Cebolla)

Estado: HOST Rust y QEMU CPL3, no METAL, no red real en esta sonda.
No es Tor y no ofrece anonimato, cifrado nuevo ni ruteo por repetidores.
La inspiracion es separar responsabilidades; Tor usa cifrado por salto
y varias maquinas, REDZ usa limites locales que solo se reducen.
Referencias: [Tor Project, overview](https://support.torproject.org/about-tor/how-tor-works/overview/)
y [NIST SP 800-207](https://www.nist.gov/publications/zero-trust-architecture).

## Regla del propietario

El propietario es la autoridad inicial para una tupla exacta de
principal, servicio, peer, direccion, transporte, zona y puerto. No
hay permisos por IP sola, comodines ni autorizacion de identidad global.
Cada una de las seis capas valida o reduce, nunca aumenta.

1. Identity: principal autenticado por IPC (modelo local en esta prueba).
2. Application: servicio y capacidades.
3. Object: origen, clase y buffer exacto.
4. Destination: peer, direccion, zona y puerto.
5. Protocol: tipo de transporte y clase de datos.
6. Budget: concurrencia, bytes y plazo.

La politica efectiva es una interseccion. Si una regla no aparece en
cualquier capa, se deniega. Si aparece con limites mayores, sigue
vigente el minimo anterior. Solo se compone en orden canonico y
se rechaza rol repetido o ausente. Los bits de auditoria identifican
que capa veto, sin mandar esa informacion al peer Internet.
La composicion puede hacerse fuera del carril rapido; durante envio
se verifica objeto vivo y ticket REDZ antes de publicar.

## Datos PC Soberano

Clases separadas: protocolo, publico, TLS opaco, privado, archivo,
credencial y portapapeles. Las cuatro ultimas no entran a este perfil
de red, incluso si todas las capas piden permitirlas. TLS opaco
necesita opt-in de propietario y de todas las capas. No inspecciona
contenido cifrado, no impide que un endpoint autorizado codifique
informacion sensible por otros canales si posee esa informacion.
Un expediente de exportacion explicito del propietario necesita su
propia capacidad de desclasificacion; todavia no existe aqui.

Gateway tiene un banco propio de ocho buffers de hasta 512 B.
Comprueba la clase y tupla antes de copiar; conserva copia inmutable
ligada a handle de epoca, serial y slot. La aplicacion solicita el
envio de un objeto, nunca proporciona otro puntero, label u offset a
dispatch. Cada objeto reclamado es de un solo uso, incluso si se
cierra antes de consumirlo; no puede reabrirse con otro ticket. Se
cobra el numero exacto de bytes a REDZ antes de llamar al transporte,
y el cursor avanza secuencialmente. Si cambia epoca, se retira objeto,
se excede cuota/plazo o falla una validacion, no se llama al callback.
La revocacion global invalida tickets y registros. El perfil es de
laboratorio, no promesa de borrado criptografico de memoria.

Perfil solo recepcion: mascara egress cero, un objeto publico saliente
se rechaza ANTES de copiarlo al banco mientras uno entrante sigue
funcionando. No confundimos esto con navegar HTTPS sin enviar ni un
paquete: TLS y TCP requieren salida de control autorizada. Tampoco
significa que el usuario pueda cambiar el label de un objeto.

## Evidencia

- 31 pruebas Rust HOST, Clippy limpio y build x86_64-unknown-none.
- Las 64 combinaciones de seis capas (incluida ninguna denegacion y
  las seis denegando); 64 combinaciones del minimo de cuotas.
- Credenciales, archivos, privados, portapapeles, cambio de principal,
  destino, direccion, repeticion de objeto, slot revocado/reutilizado,
  epoca, limite de sesiones, reloj y tamano invalido.
- [Sonda QEMU](../../Reports/redz-layers-guest.json), siete arranques
  CPL3 sin NIC: positivo repetido, las 64 combinaciones, datos privados
  y perfil solo recepcion, replay y objeto revocado, cuota/reloj,
  revocacion global. CS 0x23, PTE verificadas, supervisor previo 791 B.
- Cero cambios en CORE, EFI, METAL o las pruebas anteriores de YouTube.

## Reproducir

    cargo test --manifest-path REDZ/layers/Cargo.toml --locked --offline
    cargo clippy --manifest-path REDZ/layers/Cargo.toml --locked --offline --all-targets -- -D warnings
    python -B -m tools red_onion_guest
    python -B -m tools red_onion_guest --review

## Pendiente de integracion

Los seis limites hoy son estructuras Rust en el mismo servicio de
laboratorio, NO seis dominios independientes ni autenticacion real.
Gateway::store y las entradas de politica solo las podra invocar la
autoridad BMO mediante IPC: si un proceso no confiable puede llamar
directamente a estas APIs y fabricar Key o Class, el modelo no prueba
aislamiento. Las epocas deben ser unicas por guardian; no se aceptan
handles de instancia exterior. No confundir byte budget por sesion
con cuota global perpetua. El reloj real BMO, la frontera de procesos,
la propiedad de los buffers y el circuito de red real deben probarse
antes de integrar esta cebolla al tunel de YouTube. El modelo no
sustituye la proteccion por paginas e IOMMU ya probada.

## Ruta protegida adicional
[REDZ RemoteOnly](../routes/README.md) veto de salida directa, no
fallback si falla el relay, probado con canario Q35 y CONNECT Brave.
El relay HOST anterior no cumple privacidad de IP.
