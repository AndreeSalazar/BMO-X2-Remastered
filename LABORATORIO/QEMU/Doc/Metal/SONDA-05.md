# SONDA 05 / cancelacion y reapertura de servicios

**Estado: un arranque fisico observado y banco QEMU.**
Solo para Ryzen 5 5600X de referencia. Sin DMA, USB, control de GPU
ni escritorio. La [04B](SONDA-RUST.md) es otra imagen.

El [perfil del proyecto](../../kernel/boot/ryzen_recovery.conf) salta
el menu de Limine con `timeout: 0` y `quiet: yes`. La seleccion de UEFI
pertenece al firmware. El medio con el menu anterior sigue siendo distinto
hasta una instalacion explicita. La animacion pertenece a otro perfil.

## Resultado en Ryzen

El panel fotografiado en un arranque fisico del 18 de diciembre de 2026
(hora local) muestra `FASE ESTADO 09 52`, `ALTA BAJA FFF FFF`,
`BAJA FASE 40 04`, `RECHAZOS 2 2` y
`FIN / REINICIO 255 LOTES OK`. Ambos servicios muestran `7C000080`
y `303` llamadas. El HPET indica `0429B17E` y el identificador ACPI
coincide con el de MMIO (`10228201`). La comprobacion posterior en
Windows cotejo los tres archivos del medio con el manifiesto.

Es una observacion de pantalla en un equipo. No equivale a una
captura del estado interno en metal, a una prueba de repetibilidad
ni al cierre del perfil integrado. La captura de abajo sigue siendo QEMU.

## Lectura en la placa

Seleccionar BMO-X2_R y confirmar MASTER + RUST 05. Fotografiar el panel
completo y reiniciar con el boton fisico al final. Si permanece fijo,
conservar la foto del ultimo estado. No hay teclado ni registro en disco.
No extrapolar el resultado a otros equipos. Sigue siendo posible perder
un pulso local o quedar en HLT sin vigilancia externa.

![Resultado de la 05 en QEMU](../../Reports/ryzen-recovery.png)

| Fila en hexadecimal | Significado |
|---|---|
| FASE ESTADO | Solo 09 52 con el pie de exito confirma la prueba |
| MADT HPET | FFF y periodo de la placa en fs |
| ALTA BAJA | FFF FFF tras doce altas y doce acuses finales |
| BAJA FASE | 40 04 es la cancelacion solicitada y el cierre del otro extremo |
| SUMA A B | 7C000080 en ambos. El BSP coteja los 64 bits incluido el rol |
| CALLS A B | 303 por proceso en la segunda sesion, 771 en decimal |
| RECHAZOS | 2 y 2. Se rechazaron el canal y el cierre de la sesion vieja |
| IPI WAIT | Recibos de la segunda sesion. B debe registrar al menos uno en cada sesion |
| ACPI MMIO y PASO DATO | Identificadores y avance del reloj como en 04B |
| Pie | FIN / REINICIO 255 LOTES OK |

En caso de parada, las fases 2 a 6 se interpretan como en 04B. La 7
indica la primera pareja y la 8 con alta completa la reapertura. 44
indica baja, 54 plazo de barrera y 58 fallo interno. Un 52 con fase
8 tampoco basta. BAJA FASE procede del historial guardado al reabrir.
Si no hubo reapertura puede quedar a cero incluso despues de un fallo.

## Aislamiento y prueba

A cancela su canal tras 32 intercambios. El BSP verifica retirada
y recargas antes de limpiar y remapear. B asume la coordinacion con
handles nuevos. Los 255 lotes completos pertenecen a la segunda pareja.
Los dos acumulados son 37C000080h y 47C000080h. La [regla de la 05](../Rule-RING0.md)
conserva la aritmetica de 32 bits del contador. El #PF de usuario cierra
sin reintento en esta imagen. El [banco Q35](../Ring3/RESIDENTE.md)
tiene su propio contrato de recuperacion. Nunca instalarlo en la placa.

- Verde en QEMU para 38 arranques, doble enlace, 68 mutaciones y doce
  rechazos NASM. El [informe](../../Reports/ryzen-recovery.json) conserva
  el resultado por caso. Sin cancelar o cancelando demasiado pronto se
  deniega el exito aunque coincidan las sumas. Los acuses perdidos o
  caducos bloquean el reciclaje. El [oraculo](../../tools/amd/recovery_checks.py)
  comprueba los resultados de RAM frente a la pantalla y al trabajo esperado.
- 7612 B de NASM, 3879 B criticos y 3733 B de politica. Margenes por
  pagina de 217 y 363 B. ELF de 33056 B. Datos de Ring 0 de 92 KiB y
  12 KiB de usuario con 727 B de Rust. 112 KiB totales con ambas RX.
  El panel prestado usa 688128 B por dibujo. El [manifiesto](../../kernel/manifest.json)
  registra costes y casos negativos por modulo bajo ryzen_recovery.
- Amarillo para repetibilidad y alcance fuera de este arranque. CPU de los dos procesos QEMU
  normales, 10.5469 y 10.4531 s incluido el firmware. Sin medida de
  consumo electrico, temperatura ni latencia fisica. Rojo para congelar
  o transferir el framebuffer. El [escritorio Rust](../Ring3/ESCRITORIO-QEMU.md)
  se ejecuta en una imagen QEMU independiente.

## Verificacion y vuelta

```powershell
python -B -m tools rust_probe --recovery
python -B -m tools rust_probe --recovery --review --media A:/
python -B -m tools review_ring0
```

Para revisar una corrida local sin volver a arrancar las maquinas virtuales,
usar `python -B -m tools rust_probe --recovery --review-run build/host/rust05-<id>`
con la carpeta que imprime el banco. El revisor vuelve a enlazar y compara
el perfil, los resultados de los casos, las marcas y las capturas originales.
En los casos con retirada concluida, tambien exige `final.bin` y contrasta
la imagen, los estados de los dos servicios y el acuse de generacion final
de cada uno de los doce LAPIC, incluido el BSP. No basta la mascara del
panel. Los casos bloqueados no cuentan como acuse confirmado cuando no
hay captura de RAM.
Una captura, marca o informe faltante o distinto impide dar verde. No cambia
`Reports/` ni instala archivos de arranque. El resultado sigue siendo QEMU.

Para confirmar el medio y la topologia real desde Windows sin enlazar
ni arrancar QEMU:
```powershell
python -B -m tools rust_probe --recovery --preflight --media A:/
```
Coteja las tres huellas con el manifiesto y la configuracion de referencia;
lee la MADT y comprueba por CPUID los doce LAPIC en seis nucleos. No
escribe el volumen ni cambia el estado de cierre. El arranque de la
sonda y la foto completa siguen pendientes de verificacion en placa.

El primer comando usa volumenes virtuales. El segundo lee los tres
archivos del medio y detecta tambien una configuracion antigua. La copia anterior se conserva localmente bajo
`build/host/respaldo-rust04b-4e53616/EFI/BMO-X2`. Para volver a la
04B restaurar solo entry.elf y limine.conf y verificar con
`python -B -m tools rust_probe --review --media A:/`. Conservar BOOTX64.EFI
y la entrada de arranque BMO-X2_R.
