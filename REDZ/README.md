# REDZ: lenguaje declarativo de red de BMO

Suite: [VERSION](VERSION) / [CHANGELOG](CHANGELOG.md). El compilador
y formato base conservan 0.1.0/v1. [Control](control/README.md)
separa el protocolo del terminal y la autoridad del canal.
[Navegacion temporal](navigation/README.md) limita cada visita.

**Estado HOST.** Compilador y biblioteca Rust propios; no es una nueva
puerta del kernel, ni servidor ni cortafuegos integrado. REDZ pertenece
a [RED MAESTRO](../Doc/Ring3/RED-MAESTRO.md), con cero bytes agregados a
Ring 0. Se compila la biblioteca para x86_64-unknown-none, pero aun no se
ejecuta como servicio de BMO. El trabajo de HTTP queda separado: [REDZ HTTP incremental](http/README.md)
y [matriz de maduracion](http/RULES.md).
La [cabina de perfiles](profiles/README.md) separa origenes y propositos.

## Motivo

Rust protege la manipulacion de memoria y representa los tipos de red.
REDZ limita **que** comunicacion puede solicitar una instancia, bajo
que identidad, alcance, tiempo y cuota. Los guardianes de BMO conservan
la autoridad efectiva. Incompatible no significa inmune.

Inspiracion: listas de control por defecto denegadas, permisos por
capacidades y contratos BMO INVOKE/WAIT. REDZ tiene sintaxis y formato
propios. No es Rust, NASM, un firewall de otro OS, ni una VM de proposito
general. No admite bucles, llamadas, punteros, comodines, shell, codigo
arbitrario o reglas remotas. El parser puro vive en Rust no_std y
forbid(unsafe_code), sin crates externos.

## Sintaxis v1

```redz
redz 1
default deny
# ejemplo local: no es una concesion real
allow ingress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 2 bytes 65536 ms 5000
allow egress service 7 principal 42 peer 3 tcp port 443 zone lab sessions 1 bytes 32768 ms 2500
```

Cabecera y default deny obligatorios. Una regla por linea, campos en
orden exacto, numeros decimales positivos; comentarios de linea con #.
ASCII y CRLF/LF. La direccion es ingress o egress; el transporte tcp o
udp; zona lab, loopback, lan o internet. Sin patrones ni reglas parciales.
Puerto: 1..65535. Los IDs service/principal/peer son u32 no cero,
resueltos localmente por el anfitrion de confianza; no son direcciones,
handles, texto de cabecera HTTP ni pruebas de autenticacion. El puerto
identifica el extremo que declara la politica, no un permiso al hardware.
Una zona o un principal no se deducen de texto enviado por otro equipo.
Una clave completa determina una sola regla; repetirla, aun identica,
es error. Dos direcciones son dos claves. No se aceptan permisos globales.

Limites v1: fuente 16 KiB, linea 256 B, 64 reglas, 8 sesiones concurrentes
por regla, 32 globales por Gate, 1 MiB total por sesion y 60 segundos max.
No son limites de produccion ni bandwidth sostenido. Falta rate limit
por ventana y presupuesto global entre instancias. Una sesion no se
renueva por actividad y el mensaje rechazado no aumenta el saldo.
El reloj proviene de una fuente monotonica local, no de red.

## Jerarquia y cooperacion

| Pieza | Responsabilidad y coste |
|---|---|
| compiler.rs | Fuente -> tabla ordenada, error con linea; sin autoridad |
| binary.rs | Formato REDZ LE reproducible, 8 B cabecera + 32 B/regla |
| lib.rs | Tipos cerrados, coincidencia exacta, admision contra techo local |
| gate.rs | Sesiones, creditos, ticket, caducidad, revocacion por epoca |
| bridge.rs | RustBridge valida antes del callback Rust; cero copia del payload |
| main.rs | redzc en HOST, compila/verifica localmente, no sobreescribe |
| examples/cooperation.rs | Demostracion sintetica de REDZ + Rust, sin conexiones |

El codigo de un paquete REDZ **solicita**, no autoriza. Se verifica su
binario, se coteja cada clave y cada cuota contra un techo de confianza
independiente, y se rechaza toda ampliacion. El cargador local futuro
debe autenticar origen, integridad, version, registro de instancias y
techo real. El verificador de estructura no es una firma ni valida
procedencia. Una politica de un paquete jamas puede ser su propio techo.

El adaptador recibe un contexto ya validado localmente, abre una sesion
opaca y cobra los bytes antes de ejecutar el manejador Rust. Un payload
denegado no llega al callback. El callback no recibe ni puede fabricar
un handle del kernel. Si el manejador devuelve error, no se retorna el
credito de esos bytes. Una revocacion invalida tickets, claves repetidas
con otro propietario, y solicitudes caducas. Una nueva politica requiere
epoca estrictamente mayor, revocacion previa y nueva admision.
La API HOST requiere serializacion por el propietario de las colas;
no prueba paralelismo, distribucion entre procesos ni separacion fisica.

**Limite de confianza:** alguien que comparte el mismo proceso podria
omitir la biblioteca o fabricar datos de contexto Rust. En BMO real,
la comprobacion tiene que vivir en el servicio receptor, con IPC y
capacidades que no se puedan fabricar. Un contexto entrante debe
verificarse en la tabla local de identidad/transportes; el reloj y las
epocas no pueden venir del llamante remoto. Las epocas/os tickets deben
ser unicos por dominio y no reutilizarse tras reinicio. El resultado de
REDZ es una decision local, no una autoridad sobre memoria, IRQ, NIC,
DMA, disco o CPU. No asigna operaciones INVOKE.

## Formato compilado REDZ v1

Cabecera: [magic REDZ 4 B, version u16=1, count u16] en little endian.
Cada registro de 32 B: direction u8, transport u8, zone u8, reservado
cero u8, puerto u16, sesiones u16, service/principal/peer u32 cada uno,
bytes u32, ms u32, reservado cero u32. Orden lexicografico de los campos
de Key; sin duplicados, huecos ni bytes finales. Version/desconocidos,
reservados distintos, IDs cero, cuotas fuera de rango, truncamiento,
orden no canonico y longitudes incompatibles se rechazan antes de
crear una tabla. No se ejecuta codigo nativo recibido.

Codigos: ingress=1 egress=2; tcp=1 udp=2; lab=1 loopback=2 lan=3
internet=4. Total 8..2056 B. Dos reglas producen 72 B deterministas.
Deny-all produce 8 B y cero reglas. La puerta permanece cerrada si no
hay politica admitida. Fijar una huella y firma de paquete durante
admision futura, no confundir estructura con autenticidad.

## Banco y reproduccion

```powershell
cargo test --manifest-path REDZ/Cargo.toml --offline
cargo clippy --manifest-path REDZ/Cargo.toml --offline --all-targets -- -D warnings
cargo build --manifest-path REDZ/Cargo.toml --lib --target x86_64-unknown-none --release --offline
cargo run --manifest-path REDZ/Cargo.toml --release --offline --example cooperation
cargo run --manifest-path REDZ/Cargo.toml --release --offline -- compile REDZ/examples/lab.redz build/redz-lab.rdz
cargo run --manifest-path REDZ/Cargo.toml --release --offline -- verify build/redz-lab.rdz
```

La ultima compilacion exige que el archivo de salida no exista.
No borra ni reescribe paquetes anteriores. Pruebas de HOST: 24 casos,
576 mutaciones unitarias de bit, 4096 vectores sinteticos, ocho casos
del CLI y demo de cooperacion. 2056 B tabla fija, 3360 B Gate,
24 B ticket medidos por sizeof en HOST, sin buffers de red ni pilas.
Consultar evidencia [redz-host.json](../Reports/redz-host.json).
La rlib bare-metal es un archivo de biblioteca, no tamano RX enlazado.
No se arranco QEMU, no se uso la NIC ni se midio rendimiento fisico.

## Siguiente frontera

1. Incorporar el cargador autenticado y el techo de recursos del perfil
   BMO al servicio de politica independiente en CPL3.
2. Vincular REDZ al adaptador Rust, con claves locales, reloj, cuotas
   agregadas, identidad de generacion y revocacion por IPC.
3. Demostrar que un cliente que llama fuera del puente no obtiene
   autoridad, y que otros servicios continuan al caer el parser.
4. Medir ciclos, p95/p99, memoria y colas; precomputar la tabla y usar
   WAIT en reposo. La via rapida no elimina validacion de la concesion.
5. NIC fisica solo despues de aislamiento PCI, IRQ, DMA y drenaje
   comprobados. Un cierre logico REDZ no prueba cierre de socket real,
   retirada de DMA, invalidacion o entrega de IRQ.

El avance no altera el [cierre de Ring 0](../Doc/Arquitectura/CIERRE-V1.md).
