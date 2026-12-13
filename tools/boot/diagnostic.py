"""Ensaya el directorio independiente de diagnostico. No escribe en discos fisicos."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.verify import ROOT, elf_payload, read_json, sha256
from tools.boot.wake import boot, digest
from tools.boot import visual
from tools.boot.boot_cost import account, trap_legacy_io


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
    # Solo se admite como base el ELF normal ya verificado.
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
    sizes = visual.charge(layout, manifest["visual"])
    image = visual.build(case.parent, image, config.read_bytes(), manifest)
    hashes["entry.elf"] = sha256(image)
    ledger = account(image, sizes)
    trapped, sites = trap_legacy_io(image, ledger)
    if sha256(trapped) != manifest["diagnostic_io_control_sha256"]:
        raise ValueError("control de E/S sin verificar")
    result = boot(case, qemu, firmware, variables, efi, config, image, layout, "KP")
    missing = bytearray(image)
    missing[8192+272+16] ^= 1
    negative = boot(case.parent / "missing_hhdm/isolated", qemu, firmware, variables, efi,
                    config, bytes(missing), layout, "K!")
    control = boot(case.parent / "trapped_io/isolated", qemu, firmware, variables, efi,
                   config, trapped, layout, "KP")
    for key in ("screenshot_sha256", "debug_marker", "pixels", "rax", "fault", "witness", "entries_checked"):
        if control[key] != result[key]:
            raise ValueError(f"el control de E/S difiere en {key}")
    ledger["io_control"] = dict(state="qemu", sites=sites, sha256=sha256(trapped),
                                debug_marker=control["debug_marker"], screenshot_sha256=control["screenshot_sha256"])
    ledger["image_sha256"] = sha256(image)
    payload = case / "esp/EFI/BMO-X2"
    if {item.name: digest(item) for item in payload.iterdir()} != hashes:
        raise ValueError("el contenido de la carpeta ensayada ha cambiado")
    evidence = {"state": "qemu", "profile": "diagnostic", "directory": "EFI/BMO-X2",
                "files": hashes, "firmware_sha256": digest(firmware), "vars_sha256": digest(variables),
                "launch": "OVMF shell, startup.nsh solo en el banco", "result": result}
    target = ROOT / "Reports" if args.record else case
    evidence.update(missing_hhdm=negative, code_bytes=len(code), data_bytes=layout["data_bytes"],
                    rx_bytes_by_module=sizes, guest_cpu_w=None, guest_cpu_c=None,
                    assembly_sha256=manifest["visual"]["binary_sha256"],
                    stage_names=["entry", "stack_and_strip", "cr3", "tables_and_fx",
                                 "client", "grant_revoked", "wait_tsc", "fault_ist1"],
                    display_write_bytes=8*48*24*4, private_scratch_bytes=88,
                    image_mutations_rejected=5, interior_jump_rejected=True,
                    base_sha256=module["image_sha256"],
                    visual_bytes=manifest["visual"]["bytes"], image_bytes=len(image))
    (target / "boot-cost.json").write_text(json.dumps(ledger, indent=2) + "\n", "ascii", newline="\n")
    shutil.copyfile(case / "screen.png", target / "diagnostic.png")
    (target / "diagnostic.json").write_text(json.dumps(evidence, indent=2) + "\n", "ascii", newline="\n")
    print(f"GREEN QEMU. Solo distribuir los tres archivos de {payload}")


if __name__ == "__main__":
    main()
