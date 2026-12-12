"""Ensaya el directorio independiente de diagnostico. No escribe en discos fisicos."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from verify import ROOT, elf_payload, read_json, sha256
from wake import boot, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="directorio de wake.py bajo build/host")
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--qemu", type=Path, default=Path(os.environ.get("ProgramFiles", "C:/Program Files"))
                        / "qemu/qemu-system-x86_64.exe")
    args = parser.parse_args()
    source = args.run.resolve()
    if source.parent != ROOT / "build/host":
        parser.error("se requiere una corrida local de wake.py")
    subprocess.run([sys.executable, "-B", "tools/verify.py", "--profile", "elf64",
                    "--run-dir", source], cwd=ROOT, check=True)
    manifest = read_json(ROOT / "kernel/manifest.json")
    module = next(m for m in manifest["modules"] if m["id"] == "entry")
    efi = ROOT / "build/limine/limine-binary/BOOTX64.EFI"
    config = ROOT / "kernel/boot/diagnostic.conf"
    image = (source / "entry.elf").read_bytes()
    report = read_json(ROOT / "Reports/ring0-entry.json")
    hashes = {"BOOTX64.EFI": manifest["bootloader"]["efi_sha256"],
              "entry.elf": module["image_sha256"], "limine.conf": digest(config)}
    # Solo el ELF normal del manifiesto. Ninguna variante con hardware Q35.
    if (digest(efi) != hashes["BOOTX64.EFI"] or sha256(image) != hashes["entry.elf"]
            or report["normal"]["image_sha256"] != sha256(image)
            or report["normal"]["debug_marker"] != "KU"
            or (source / "repeat.elf").read_bytes() != image
            or report["byte_verification"]["dependency_sha256"] !=
            read_json(source / "entry.json")["dependency_sha256"]):
        raise ValueError("imagen, dependencias o cargador sin evidencia vigente")
    code, layout = elf_payload(image, module)
    layout["code_bytes"] = len(code)
    qemu = args.qemu.resolve()
    firmware = qemu.parent / "share/edk2-x86_64-code.fd"
    variables = qemu.parent / "share/edk2-i386-vars.fd"
    case = Path(tempfile.mkdtemp(prefix="diagnostic-", dir=source.parent)) / "isolated"
    result = boot(case, qemu, firmware, variables, efi, config, image, layout, "KU")
    payload = case / "esp/EFI/BMO-X2"
    if {item.name: digest(item) for item in payload.iterdir()} != hashes:
        raise ValueError("el contenido de la carpeta ensayada ha cambiado")
    evidence = {"state": "qemu", "profile": "diagnostic", "directory": "EFI/BMO-X2",
                "files": hashes, "firmware_sha256": digest(firmware), "vars_sha256": digest(variables),
                "launch": "OVMF shell, startup.nsh solo en el banco", "result": result}
    target = ROOT / "Reports" if args.record else case
    (target / "diagnostic.json").write_text(json.dumps(evidence, indent=2) + "\n", "ascii", newline="\n")
    print(f"GREEN QEMU. Solo distribuir los tres archivos de {payload}")


if __name__ == "__main__":
    main()
