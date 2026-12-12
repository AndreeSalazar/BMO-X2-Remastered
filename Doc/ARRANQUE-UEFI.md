# Primer despertar UEFI

Estado `qemu`. NASM 3.02 ensambla el prototipo x86-64. LLD enlaza un ELF
con codigo RX y datos RW/NX. EDK2 arranca Limine 12.11.3, que entrega
long mode y un framebuffer segun la revision base 3 del protocolo.
La entrada cambia a su pila propia, dibuja una marca turquesa de 48 x 24
pixeles e instala GDT e IDT propias. Un byte de datos selecciona entre
las sondas #UD, #GP y #PF. El banco observa `KU` para #UD, `KG`
para #GP, `KP` para #PF y `F` si falta el framebuffer.
[Protocolo Limine](https://github.com/limine-bootloader/limine-protocol/blob/trunk/PROTOCOL.md).

| Medida | Bytes |
|---|---:|
| Entrada | 247 / 512 |
| Codigo de CPU y fallos | 23 + 126 |
| Codigo total | 396 / 8,192 |
| Pila BSP y pila IST1 | 4,096 + 4,096 |
| Datos inicializados en el ELF | 600 |
| Datos mapeados, incluidas pilas y alineacion | 12,288 / 16,384 |

La entrada esta en `0xffffffff80000000`. QEMU observa CPL0, IF=0, GDTR,
IDTR, TR y ambos marcos #UD y #GP dentro de la pila BSP. #GP registra
`0x48` al cargar un selector fuera de la GDT ampliada. #PF lee
`0x1000` en el mapa de la entrega probada y registra CR2 y error 0.
Su marco ocupa 48 bytes en IST1 y contiene el RSP anterior de la pila BSP.
El banco compara dos enlaces, rechaza segmentos RWX, puertas elevadas a
DPL3, #PF sin IST1 y un IST1 que solape la pila BSP.
La variante sin framebuffer conserva codigo y pila y se detiene antes
de instalar tablas.
[Informe](../Reports/ring0-entry.json) y [captura](../Reports/ring0-entry.png).

La sonda admite un framebuffer RGB de 32 bits con mascaras de 8 bits
en desplazamientos 16, 8 y 0. El mapa de paginas sigue siendo de Limine.
El marco #UD de modo largo usa cinco qwords. #GP y #PF agregan
el codigo de error en un sexto qword. IST1 fuerza el cambio de pila
en la puerta #PF, aunque la sonda permanezca en CPL0.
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
