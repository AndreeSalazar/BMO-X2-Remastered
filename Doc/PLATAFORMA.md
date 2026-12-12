# Plataforma antes del primer IRQ fisico

## Alcance del hito

| Carril | Evidencia | Limite |
|---|---|---|
| Verde metal visual | [Ocho marcas de 677ffd5](../Reports/metal-677ffd5.json) y hashes coincidentes despues del arranque | Un equipo, una observacion. La foto no registra CR3, tiempos ni los 16 retornos. |
| Verde host | [MADT](../Reports/acpi-host.json) con dos lecturas iguales y seis pruebas Rust | Windows entrega una copia. Falta adquirirla y contrastarla desde BMO-X2. |
| Verde QEMU | [Control PIC/PIT](../Reports/boot-cost.json) con 19 sitios sustituidos por UD2 | El camino observado llega al final sin esos OUT. Las instrucciones originales siguen presentes en el ELF de diagnostico. |
| Amarillo | HPET, FACP, MCFG e IVRS tienen cabecera, longitud y checksum validos en el anfitrion | Falta interpretar contenido, alcance y conflictos. |
| Rojo | Usar el perfil fijo Q35 en metal o dar permisos de hardware a partir del informe del host | Ninguna concesion de MMIO, IRQ o DMA. |

## Inventario de lectura

El [adaptador](../tools/inspect_acpi.py) usa
[GetSystemFirmwareTable](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemfirmwaretable)
en el equipo de desarrollo. Exige exactamente una tabla de cada firma del
perfil, longitud de hasta 64 KiB y suma correcta. Repite la lectura y
compara los bytes. Solo entrega la copia de APIC al [lector Rust](../ring3/probes/madt.rs)
por stdin del banco. El informe guarda medidas y huellas, sin tablas crudas.

El lector sigue la [MADT de ACPI 6.5, seccion 5.2.12](https://uefi.org/specs/ACPI/6.5/05_ACPI_Software_Programming_Model.html).
No usa unsafe ni asignacion dinamica en el decodificador. Admite hasta
64 identificadores de CPU habilitada, 8 IOAPIC y 16 fuentes ISA. Omite
registros desconocidos tras validar el tamano y los cuenta. Rechaza
longitudes que no avanzan, APIC activos duplicados, paginas de
control coincidentes, bases GSI duplicadas y rutas ISA ambiguas.
Un checksum valido no acredita que el hardware este disponible.

| Campo observado | Valor | Consecuencia |
|---|---|---|
| Procesadores locales | 12 registros habilitados y 20 deshabilitados | Mantener un BSP. No deducir nucleos fisicos de esos recuentos. |
| IOAPIC | ID 13 con base GSI 0 e ID 14 con base GSI 24 | Verificar la ultima entrada de cada controlador antes de asignar una ruta. |
| Sustituciones ISA | IRQ0 a GSI 2 e IRQ9 a GSI 9 | Identificar fuente, polaridad y disparo antes de habilitar. |
| NMI local | LINT1 universal | Preservar la ruta y validar su manejo antes de usar la plataforma. |

El objeto Rust sin enlazar tiene 1942 B en secciones ejecutables con
el compilador registrado y el inventario ocupa 336 B en el banco x64.
Faltan enlace, pila y medicion de ejecucion como servicio. Coste adicional
en la imagen de destino actual de 0 B. No se incluye el adaptador Windows
en el sistema. Los datos obtenidos son referencia y no deben compilarse
como direcciones fijas ni conceder autoridad.

## Siguiente prueba de plataforma

1. Obtener RSDP y mapa desde la entrega de arranque. Antes de leer, validar
   procedencia, rangos, alineacion, sumas y ausencia de solapamientos.
   Definir un prestamo de lectura acotado y revocable para un cliente.
   No exponer el mapa fisico completo ni permitir elegir direcciones.
2. Contrastar MADT en Rust dentro del sistema. Tratar registros pendientes
   o tablas contradictorias como bloqueo de la operacion afectada. Comparar
   con la referencia del mismo equipo y registrar diferencias de firmware.
3. Identificar una fuente de reloj, sus limites y el destino de interrupcion.
   Verificar rangos reales de pines y reservas. Probar una entrega acotada,
   expiracion, cancelacion, retirada y ausencia de reactivacion tardia.
   El vencimiento por TSC de la septima marca no cubre esta prueba.
4. Probar reinicio con nuevos handles, memoria aislada y espera cancelada.
   Integrar IPC y consumidor con USB solo tras validar IVRS, grupos,
   alias y retirada de DMA. Repetir bajo carga antes del cierre.

## Reproduccion

Desde el directorio del proyecto con las dependencias del banco y el
target Rust instalado. El primer comando requiere Windows y el perfil de
cinco tablas. La comprobacion historica requiere el commit 677ffd5 local.

```text
python -B tools/inspect_acpi.py
python -B tools/checkpoint.py --whpx
python -B tools/diagnostic.py build/host/uefi-XXXXXXXX
python -B tools/check_boot.py A:/EFI/BMO-X2
```

Sustituir el directorio de ejemplo por la primera corrida que muestra el
checkpoint. El ultimo comando es de lectura y tambien acepta el directorio
EFI/BMO-X2 de la prueba positiva. Contrasta las huellas con los informes
registrados y ejecuta nueve mutaciones en memoria. La comprobacion de
la foto conserva la revision humana original. Para renovar informes usar
`--record` en los tres primeros comandos segun corresponda. Conservar la
evidencia de cada equipo y revision por separado.
