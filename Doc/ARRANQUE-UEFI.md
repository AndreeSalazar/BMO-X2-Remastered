# Primer despertar UEFI

Estado `qemu`. NASM 3.02 ensambla el prototipo x86-64. LLD enlaza un ELF
con codigo RX y datos RW/NX. EDK2 arranca Limine 12.11.3, que entrega
long mode y un framebuffer segun la revision base 3 del protocolo.
La entrada cambia a su pila propia, dibuja una marca turquesa de 48 x 24
pixeles y se detiene con HLT. El diagnostico de laboratorio usa el puerto
0xE9 para observar `K` en el caso normal y `F` sin framebuffer.
[Protocolo Limine](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md).

| Medida | Bytes |
|---|---:|
| Codigo de entrada | 245 / 512 |
| Pila propia | 4,096 |
| Datos, alineacion y pila en el ELF | 4,224 |
| Datos al redondear las paginas de la imagen | 8,192 / 16,384 |

La entrada esta en `0xffffffff80000000`. QEMU observa CPL0, RSP dentro
de la pila propia y la direccion de retorno de la llamada que la usa.
El banco compara dos enlaces, desensambla el segmento RX con Capstone,
rechaza un segmento RWX y arranca una variante con la solicitud del
framebuffer anulada. La variante conserva el codigo y la reserva de pila
y se detiene sin dibujar la marca.
[Informe](../Reports/ring0-entry.json) y [captura](../Reports/ring0-entry.png).

La sonda admite un framebuffer RGB de 32 bits con mascaras de 8 bits
en desplazamientos 16, 8 y 0. Sigue usando las tablas de Limine.
El banco usa el FAT virtual de QEMU y lanza una copia privada de las
variables UEFI. La validacion en el Ryzen sigue pendiente.

## Repetir

Con NASM 3.02, LLVM LLD, QEMU con EDK2 y Python con Capstone 5.0.7, desde
la raiz del proyecto. El cargador se descarga al directorio local `build`.
El script acepta `--nasm`, `--linker` y `--qemu` si se instalaron en
otras rutas.

```powershell
New-Item -ItemType Directory -Force build/limine | Out-Null
$manifest = Get-Content kernel/manifest.json -Raw | ConvertFrom-Json
$version = $manifest.bootloader.version
$archive = 'build/limine/limine-binary.tar.gz'
$url = "https://github.com/Limine-Bootloader/Limine/releases/download/v$version/limine-binary.tar.gz"
Invoke-WebRequest $url -OutFile $archive
if ((Get-FileHash $archive).Hash -ne $manifest.bootloader.archive_sha256) {
    throw 'SHA-256 de Limine distinto del manifiesto'
}
tar -xf $archive -C build/limine limine-binary/BOOTX64.EFI
python -B tools/wake.py --efi build/limine/limine-binary/BOOTX64.EFI
```

La corrida imprime su directorio en `build/host`. Ahi deja `entry.elf`,
`boot.json`, los registros y las capturas de ambos casos.
