# HOST Rust y admision de aplicaciones

## Alcance y orden

Hoy [bmo-host](../../tools/host/src/main.rs) lee el manifiesto del kernel,
comprueba NASM y Python y coordina la sonda plana y su verificador.
[Cargo.toml](../../tools/host/Cargo.toml) declara serde y serde_json.
El banco UEFI usa [wake.py](../../tools/boot/wake.py) y
[checkpoint.py](../../tools/checkpoint.py). Conservar la comprobacion
independiente de los bytes mientras se madura Ring 0.

El comando `check-driver` ya compara la declaracion v0.1 de recursos
con la oferta del [perfil de entrada](../Dispositivos/DRIVERS-RING3.md).
No ejecuta el driver ni concede acceso a dispositivos.

**Despues del cierre de Ring 0**, ampliar el HOST para preparar programas.
Las secciones siguientes son propuestas. El HOST de desarrollo puede
correr en Windows. El destino debe arrancar desde UEFI y ejecutar los
paquetes aprobados sin necesitar el anfitrion conectado.

## Productores y contratos

El criterio de admision es el resultado enlazado, su ABI y sus
dependencias. Un mismo compilador puede emitir perfiles incompatibles.
El inventario debe explicar cual acepta y por que.

| Productor candidato | Artefacto inicial | Prueba antes de admitir |
|---|---|---|
| rustc | ELF64 estatico x86-64, sin biblioteca estandar del anfitrion | Entrada, pila, panico controlado y llamada al SDK. |
| GCC y Clang/LLVM | C y C++ freestanding para ELF64 | Validar arranque y convencion de llamada. Declarar auxiliares del compilador, constructores y runtime realmente requeridos. |
| NASM | Objeto ELF64 o Win64 segun perfil | Enlazar como cliente CPL3, comprobar simbolos y retorno. Un binario plano sin contrato de carga queda fuera. |
| MSVC y clang-cl | Objetos COFF x64 enlazados a PE32+ | Adaptador Win64, entrada y pila. Separar cliente freestanding de programa dependiente de Windows. |
| Zig y otros | Un formato y ABI ya descritos | Repetir las pruebas del perfil y registrar herramienta y opciones. |

COFF reubicable requiere enlace. ELF64 por si solo no aporta las llamadas
de Linux. PE32+ por si solo no aporta Win32. El primer perfil nativo
probara C, C++ y Rust sin dependencias implicitas del sistema anfitrion.
Antes de aceptar excepciones, TLS, RTTI, biblioteca estandar o carga
dinamica, probar cada contrato por separado.

## Modulos y dependencias propuestas

| Unidad | Consume | Produce |
|---|---|---|
| Adaptadores de compilacion y enlace | Herramientas declaradas, destino, opciones y fuentes | Artefacto, versiones, comandos y diagnostico. |
| Catalogo y lectores | Archivos como datos, con limites de tamano, cantidad y profundidad | Tipo real, arquitectura, secciones, simbolos, importaciones, recursos y huellas. |
| Resolucion de dependencias | Catalogo, perfiles de ABI y exportaciones disponibles | Grafo de dependencias, enlace elegido y motivos de rechazo. |
| Validacion | Grafo, permisos, presupuestos y contratos de carga | Plan comprobable o rechazo localizado por archivo y campo. |
| Empaquetado | Plan aceptado y bytes con las huellas revisadas | Paquete reproducible, inventario y permisos solicitados. |
| Verificacion independiente | Paquete terminado y perfil de destino | Informe de identidad y controles positivos y negativos. |
| SDK y cargador del destino | Paquete revisado, servicios y recursos disponibles | Instancia aislada o rechazo limpio en Ring 3. |

El catalogo no ejecuta archivos ni carga DLL del inventario en el proceso
del HOST. Seleccionar herramientas de compilacion por configuracion
explicita. No resolver dependencias buscando una coincidencia casual en
el PATH del desarrollador. Registrar tambien bibliotecas transitivas,
versiones, nombres, ordinales y cargas diferidas. Rechazar rutas fuera
del conjunto admitido, candidatos ambiguos y ciclos sin soporte. Limitar
la expansion de paquetes y detectar cambios de bytes entre inspeccion
y empaquetado. Una huella acredita identidad, no inocuidad.

## Paquete de destino

Evaluar **SBEF v2** solo si aporta una ventaja medible al transporte y
la verificacion. El nombre es provisional. No se heredan el formato del
padre ni sus numeros de syscall. El [ABI de Remastered](../ABI.md) usa
`WAIT(0)` e `INVOKE(1)`. El ABI 1 del BMO-X2 original los invierte.
Un paquete antiguo se rechaza salvo adaptador especifico probado.

| Grupo de campos propuesto | Validacion en HOST y en el destino |
|---|---|
| Identidad | Version del paquete, arquitectura, perfil de CPU, ABI, punto de entrada y huellas de todos los miembros. |
| Memoria | Segmentos, alineacion, longitud en archivo y memoria, ceros, solapamientos, permisos finales y entrada dentro de RX. |
| Dependencias | Modulos, versiones de servicio, simbolos y huellas. Incluir runtime y bibliotecas si el perfil los exige. |
| Recursos | Limites de memoria, pila, hilos, handles y canales con unidades explicitas. |
| Solicitudes | Operacion, objeto, alcance y necesidad. Nunca guardar tokens vivos en el paquete. |

Ejemplo parcial de requisitos de un reproductor. Es una propuesta de
lectura para el desarrollador, sin formato de paquete aprobado.

```toml
[application]
name = "MusicPlayer"
architecture = "x86_64"

[resources]
memory_mib = 64

[[requests]]
service = "audio"
operation = "play"
scope = "own_session"

[[requests]]
service = "files"
operation = "read"
scope = "user_selected_file"
```

El reproductor solicita reproducir audio y leer el archivo elegido.
Debe probarse que puede reproducirlo en su sesion sin obtener
acceso al microfono, a otros archivos, a la red ni al dispositivo de
audio. Los 64 MiB son una peticion de ejemplo, no una reserva del kernel.

El cargador de Ring 3 vuelve a validar los bytes que usara. Una
aplicacion nativa entra por el SDK. Un PE que requiera Win64 pasa por
[PROTON-X y CASA](PROTON-X-CASA.md). El HOST puede preparar el PE y
su runtime en el mismo paquete sin convertir sus llamadas a Win32 en
llamadas nativas. La politica de permisos y los limites efectivos se
resuelven en el destino bajo [Rule-RING3](../Rule-RING3.md).

## Criterios de entrega

1. Construir dos veces el mismo cliente con herramientas fijadas y
   comparar bytes, plan, huellas y dependencias. Explicar cualquier
   diferencia antes de publicar. Introducir una alteracion y comprobar
   que la rechazan el verificador y el cargador.
2. Probar un mismo intercambio de IPC desde cada productor. Repetir con
   ABI antiguo, seccion RWX, segmento truncado, cuota insuficiente,
   dependencia ausente y DLL ambigua. No ejecutar callbacks tras rechazo.
3. Documentar los perfiles aceptados, parciales y bloqueados. Conservar
   las mediciones de [SEMAFOROS](../SEMAFOROS.md) por unidad. Ningun
   resultado en Windows equivale a ejecutar el programa en Remastered.
4. Para llevar el HOST al destino, disponer primero de archivos, memoria,
   procesos, diagnostico y herramientas nativas. Probar que BMO-X2 puede
   producir paquetes. Para declarar autocompilacion, reconstruir desde
   fuentes las herramientas y la imagen, verificarla y arrancarla sin
   depender de Windows, Linux o macOS durante la reconstruccion.
