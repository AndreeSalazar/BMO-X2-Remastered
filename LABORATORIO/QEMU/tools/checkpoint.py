"""Repite el perfil host/QEMU sin promocion automatica a metal."""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.core import fault_contract as faults
from tools.core.resources import inventory, source_lines
from tools.input.usb_bench import bench
from tools.verify import ROOT, read_json, sha256


def run(*args):
    output = subprocess.check_output(args, cwd=ROOT, text=True)
    print(output, end="", flush=True)
    return output


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def boot(efi, *options):
    output = run(sys.executable, "-B", "-m", "tools.boot.wake", "--efi", efi, *options)
    folder = Path(re.search(r"^Artefactos en (.+)$", output, re.M)[1]).resolve()
    require(folder.parent == ROOT / "build/host", "directorio de arranque inesperado")
    report = read_json(folder / "boot.json")
    require(report["state"] == "qemu" and report["reproducible_elf"], "estado de banco invalido")
    return folder, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--efi", default="build/limine/limine-binary/BOOTX64.EFI")
    parser.add_argument("--whpx", action="store_true", help="repetir los fallos del emisor con WHPX")
    parser.add_argument("--record", action="store_true", help="actualiza Reports tras validar ambos bancos")
    args = parser.parse_args()
    source_lines(ROOT)
    run(sys.executable, "-B", "tools/verify.py", "--self-test")
    source = "ring3/drivers/usb-hid-boot/src/lib.rs"
    digest = sha256((ROOT / source).read_bytes())
    cargo = ["--offline", "--locked", "--manifest-path", "ring3/drivers/usb-hid-boot/Cargo.toml",
             "--target-dir", "build/hid-boot"]
    tests = run("cargo", "test", *cargo, "--lib")
    count = int(re.search(r"test result: ok[.] (\d+) passed", tests)[1])
    require(count >= 5, "faltan pruebas HID")
    run("cargo", "build", *cargo, "--release", "--target", "x86_64-unknown-none")
    folder, report = boot(args.efi)
    _, usb = boot(args.efi, "--usb-input")
    verification = report["byte_verification"]
    require(verification == usb["byte_verification"], "enlaces o dependencias distintos")
    cases = [name for name, item in report.items() if isinstance(item, dict) and "debug_marker" in item]
    require(len(cases) == 11 + len(faults.CASES), "banco incompleto")
    for name in cases:
        require(report[name]["image_sha256"] == usb[name]["image_sha256"], f"ELF distinto en {name}")
        require("qemu_usb_devices" not in report[name] and usb[name]["qemu_usb_devices"], name)
    client = report["first_client"]["client"]
    require(client == usb["first_client"]["client"], "resultados CPL3 distintos")
    require(report["sender_fault"]["client"] == usb["sender_fault"]["client"], "fallo de emisor distinto")
    require(report["irq_timeout"]["client"] == usb["irq_timeout"]["client"], "timeout distinto")
    for name in faults.BY_NAME:
        for key in ("client", "sender_fault"):
            require(report[name][key] == usb[name][key], f"relevo distinto en {name}")
    policy = report["authority"]["policy"]
    require(policy == usb["authority"]["policy"] and len(policy["rax_rdx"]) == 32, "autoridad distinta")
    if args.whpx:
        from tools.boot.wake import whpx_faults
        report["whpx"] = whpx_faults(folder, report, Path(args.efi))
        (folder / "boot.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    transport = bench(folder)
    require(sha256((ROOT / source).read_bytes()) == digest, "HID cambio durante la prueba")
    for name, expected in verification["dependency_sha256"].items():
        require(sha256((ROOT / name).read_bytes()) == expected, f"cambio durante la prueba en {name}")
    resources = inventory(ROOT, verification, transport)
    observed = {name: report[name]["sender_fault"]["observed"] for name in faults.BY_NAME}
    for name, passed in observed.items():
        lane = "green" if passed else "yellow"
        resources[lane].append("TCG " + name + (" observado" if passed else " sin observar, solo UD2 de control"))
    if args.whpx:
        resources["green"].append("WHPX, siete vectores del emisor y continuidad del receptor")
    summary = {
        "schema": 1,
        "decoder": {
            "state": "host", "source": source, "source_sha256": digest,
            "tests_passed": count, "rustc": report["rustc"].split()[1],
            "freestanding_target": "x86_64-unknown-none", "freestanding_build": "pass",
        },
        "qemu": {
            "version": usb["qemu"], "machine": usb["machine"], "controller": "qemu-xhci",
            "devices": usb["normal"]["qemu_usb_devices"],
            "ring0_elf_sha256": usb["normal"]["image_sha256"], "ring0_code_bytes": verification["bytes"],
            "same_ring0_elf_as_without_usb": True, "guest_debug_marker": usb["normal"]["debug_marker"],
            "guest_probe_vector": usb["normal"]["exception"]["vector"],
            "scope": "Topologia y regresion de arranque. El transporte CPL3 se verifica en ring3-xhci.json.",
            "usb_boot_cases": cases, "client_variant_sha256": usb["first_client"]["image_sha256"],
            "guest_syscalls_verified": len(policy["rax_rdx"]) + sum(len(task["rax_rdx"]) for name in ("first_client", "irq_timeout", "sender_fault", *faults.BY_NAME)
                                          for task in report[name]["client"]["instances"]),
            "synthetic_hid_cpl3": usb["irq_timeout"]["client"]["instances"][1]["hid_events"],
            "sender_vectors_observed": observed,
            "sender_fault_sha256": usb["sender_fault"]["image_sha256"],
            "sender_fault": usb["sender_fault"]["sender_fault"],
            "irq_timeout": usb["irq_timeout"]["timing"],
            "irq_variant_sha256": usb["irq_timeout"]["image_sha256"],
            "timing": usb["first_client"]["timing"], "final_rights": client["final_rights"],
        },
    }
    target = ROOT / "Reports" if args.record else folder
    (target / "ring3-input.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="ascii")
    for name, content in (("ring3-xhci", transport), ("resources", resources)):
        (target / f"{name}.json").write_text(json.dumps(content, indent=2) + "\n", "ascii", newline="\n")
    if args.record:
        shutil.copyfile(folder / "boot.json", target / "ring0-entry.json")
        shutil.copyfile(folder / "normal/screen.png", target / "ring0-entry.png")
    status = "GREEN" if all(observed.values()) else "AMARILLO"
    print(f"{status} TCG. Metal y congelado pendientes.")


if __name__ == "__main__":
    main()
