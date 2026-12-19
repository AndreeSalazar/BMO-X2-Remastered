# Crates de Ring 3

`ring3/Cargo.toml` agrupa los crates del espacio de usuario. El primer
crate nuevo, `bmo-ring3-audio`, comparte workspace con el decodificador
USB HID existente. Ambos son `no_std`, sin dependencias externas, y usan
el mismo `Cargo.lock`. Esto no cambia como se construye Ring 0.

## Probar y jugar

Desde la raiz de BMO-X2_R:

```powershell
python -B -m tools doom_usb_live --show --clock --hud --compositor
```

WASD o flechas para moverse, raton para girar, Ctrl para disparar y
E o Espacio para usar. F5 o Super suelta el foco; F4 lo devuelve.
Es Freedoom dentro de BMO en Q35, mudo por defecto. En Windows, agrega
`--listen` para probar el [puente de audio](AUDIO.md#escuchar-en-qemu-desde-windows).

## Validar los crates

```powershell
cargo test --offline --locked --manifest-path ring3/Cargo.toml --target-dir build/ring3-cargo --workspace --all-features
python -B -m tools doom_usb_live --clock --audio-1ms
```

La primera orden ejecuta pruebas en host. La segunda compila con Cargo
para `x86_64-unknown-none`, enlaza el objeto en el Doom de Ring 3 y
comprueba PCM capturado en QEMU. El reloj y el mezclador usan Rust seguro;
la caracteristica `doom-ffi` presta vistas de C solo durante la llamada.
El mezclador C se conserva como referencia de host. La captura no verifica
altavoces ni una latencia de 1 ms. Para repetir con bloques de 5 ms y
el mismo reloj Rust, sustituir `--audio-1ms` por `--audio`.

## Crecer sin engordar Ring 0

Primero mantener el servicio de audio despierto por su propio reloj
mientras la app esta pausada. Despues enlazar un sumidero de audio
virtual y medir huecos y latencia audible. La mezcla y los permisos
de bloques van en Ring 3; una app pide una voz, no acceso al dispositivo.
No registrar crates nuevos hasta que haya otro consumidor o una
frontera clara que probar. Ver [Audio](AUDIO.md).
