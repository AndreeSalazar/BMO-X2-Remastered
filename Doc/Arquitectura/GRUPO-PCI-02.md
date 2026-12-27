# 0.2: propiedad de grupo indivisible, politica Rust

No es un driver nuevo ni una concesion de hardware. El modulo
[Ring 3](../../ring3/drivers/pci-group/src/lib.rs) es no_std, sin unsafe,
sin dependencias externas, sin llamadas MMIO, PCI, IRQ, DMA o reset.
El supervisor sigue siendo la unica autoridad de la puerta. La ficha
logica solo vive en el laboratorio y no puede abrir un handle BMO.

## Identidades de la rama fisica

| RID | PCI | Clase | Decision |
|---|---|---|---|
| 00:08.1 | 1022:1484 | 060400 | Puente, BME heredado |
| 2B:00.0 | 1022:1485 | 130000 | Miembro indivisible |
| 2B:00.1 | 1022:1486 | 108000 | Funcion de seguridad AMD, no entregar a xHCI |
| 2B:00.3 | 1022:149C | 0C0330 | xHCI, BME heredado, FLR bloqueado |
| 2B:00.4 | 1022:1487 | 040300 | Audio, FLR bloqueado |

La [sonda 17](../Metal/SONDA-17.md) ya midio 12 bajas y cinco miembros,
dos BME heredados y cinco ACS sin acreditar. La referencia actual
[HOST](../../Reports/ryzen-host.json) confirma las identidades. La rama A
tiene nueve miembros y tampoco acredita aislamiento; no mover el problema
a otro controlador sin evidencia. En particular, la funcion 1486 no es USB.
El valor cero de pendientes leido una vez no acredita drenaje. Sigue
faltando un recibo del supervisor en la misma imagen y arranque.

Referencias primarias de comportamiento del silicio, no codigo reutilizado:
[Linux VFIO](https://docs.kernel.org/driver-api/vfio.html) describe los
limites de aislamiento de dispositivos con varios RID y ACS.
[sp-pci.c](https://github.com/torvalds/linux/blob/master/drivers/crypto/ccp/sp-pci.c)
identifica el 1486 con el controlador de seguridad AMD.
[quirks.c](https://github.com/torvalds/linux/blob/master/drivers/pci/quirks.c)
registra FLR no seguro para 149C y 1487. No ejecutar FLR, reset de puente
ni ACS override. No tocar firmware ni comandos heredados para aprobar.

## Contrato y banco

Dos muestras, misma sesion, generacion, identidad y miembros ordenados;
frontera topologica/propiedad probada, doce identidades y generaciones
de acuse sin faltantes y mismo driver. Cada miembro debe acreditar
Command cerrado, fuente cerrada, pendientes conocidos, drenaje y
propietario libre. El modo observacion siempre deniega incluso si
parecen faltar cero bits. ACS no probado no puede convertirse en una
prueba de frontera. Un grupo con funcion protegida nunca se cede al
driver USB. El camino de reserva positiva es una prueba sintetica de
serializacion, no hardware. Una baja incompleta deja la ficha en
cuarentena y bloquea reapertura; no existe permiso de reset.

Se cotejan seis tests Rust (8190 mascaras CPU incompletas, 24 alteraciones
de identidad/epoca, cambios y campos ausentes por miembro, recibo viejo,
colision y funcion protegida), Clippy sin avisos y dos nuevos arranques
Q35 usb16: retirada normal del xHCI directo y perdida de pareja SMT 4
junto a cambio BME de 01:00.4. El planificador procesa los Command de
ambas muestras; la rama B siempre denegada. En Q35 el driver activo
pertenece a 00:05.0, NO al grupo B. Los acuses no se atribuyen a otro
dispositivo ni se fusionan entre imagenes.

```
cargo test --manifest-path ring3/Cargo.toml -p bmo-pci-group --locked --offline
cargo clippy --manifest-path ring3/Cargo.toml -p bmo-pci-group --all-targets --locked --offline -- -D warnings
python -B -m tools group_claim02 --review
```

[Informe](../../Reports/group-claim02.json). Cero bytes agregados a
Ring 0, cero concesiones fisicas. La siguiente prueba necesita un
grupo realmente exclusivo, o una politica de propiedad del supervisor
para TODAS sus funciones con contrato de cada funcion protegida.
No entregar una rama que contiene el procesador de seguridad al driver
xHCI. La 0.2 no se cierra con este planificador por si solo.
