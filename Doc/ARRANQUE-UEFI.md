# Primer despertar UEFI

Estado `qemu`. NASM 3.02 ensambla el prototipo x86-64. LLD enlaza un ELF
con codigo RX y datos RW/NX. EDK2 arranca Limine 12.11.3, que entrega
long mode y un framebuffer segun la revision base 3 del protocolo.
La entrada cambia a su pila propia, dibuja una marca turquesa de 48 x 24
pixeles e instala GDT e IDT propias. La sonda `ud2` entrega #UD al
manejador, que registra el vector y RIP y se detiene con HLT. El banco
observa `KU` en el puerto 0xE9 y `F` si falta el framebuffer.
[Protocolo Limine](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md).

| Medida | Bytes |
|---|---:|
| Entrada | 247 / 512 |
| Codigo de CPU y #UD | 16 + 27 |
| Codigo total | 290 / 8,192 |
| Pila propia | 4,096 |
| Datos, alineacion y pila en el ELF | 4,432 |
| Datos al redondear las paginas de la imagen | 8,192 / 16,384 |

La entrada esta en `0xffffffff80000000`. QEMU observa CPL0, IF=0, GDTR,
IDTR y el marco #UD dentro de la pila propia. El RIP registrado en el
diario coincide con el RIP que guardo la CPU. El banco compara dos
enlaces, rechaza segmentos RWX y rechaza una puerta #UD que concede
DPL3. La variante sin framebuffer conserva codigo y pila y se detiene
antes de instalar tablas.
[Informe](../Reports/ring0-entry.json) y [captura](../Reports/ring0-entry.png).

La sonda admite un framebuffer RGB de 32 bits con mascaras de 8 bits
en desplazamientos 16, 8 y 0. El mapa de paginas sigue siendo de Limine.
El marco #UD de modo largo usa cinco qwords y carece de codigo de error.
[AMD64 Architecture Programmer's Manual, Vol. 2](https://www.amd.com/content/dam/amd/en/documents/processor-tech-docs/programmer-references/24593.pdf#page=98).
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
