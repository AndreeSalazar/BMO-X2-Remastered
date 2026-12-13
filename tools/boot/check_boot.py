"""Contrastar el perfil visual registrado con sus tres archivos y su evidencia historica."""
import argparse
import hashlib
import json
import struct
import subprocess
from pathlib import Path

from tools.boot.boot_cost import PAGE, RANGES, account, split_code, trap_legacy_io

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "Reports"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def negative(image, charges):
    code = image[PAGE:PAGE+3900]
    cases = []

    def reject(name, fn, *args):
        try:
            fn(*args)
        except ValueError:
            cases.append(name)
            return
        raise ValueError(f"mutacion aceptada en {name}")

    for name, end in (("hueco", 246), ("solapamiento", 248)):
        reject(name, split_code, code, charges, dict(RANGES, entry=[(0, end)]))
    altered = dict(RANGES, entry=[(0, 248)], memory=[(248, 628)])
    reject("corte", split_code, code, dict(charges, entry=248, memory=380), altered)
    reject("coste", split_code, code, dict(charges, visual=1077))
    changed = bytearray(code)
    changed[2806] = 0x90
    reject("relleno", split_code, changed, charges)
    changed = bytearray(code)
    struct.pack_into("<i", changed, 1720, 2806-1724)
    reject("salto a relleno", split_code, changed, charges)
    for name, pos in (("permiso", 68), ("segmento", 128), ("hueco ELF", 300)):
        bad = bytearray(image)
        bad[pos] ^= 1
        reject(name, account, bad, charges)
    return cases


def historical(files):
    # La foto se revisa a mano. Una huella solo acredita la identidad del fichero.
    receipt = json.loads((REPORTS / "metal-677ffd5.json").read_bytes())
    check(receipt["commit"] == "677ffd50c639a9b281cd58939eb65aa52e8ea3a9", "revision fisica distinta")
    snapshot = json.loads(subprocess.check_output(
        ["git", "show", receipt["commit"] + ":Reports/diagnostic.json"], cwd=ROOT))
    check(receipt["files_checked_after_boot"] == snapshot["files"], "huellas historicas")
    check(receipt["photo"] == "metal-677ffd5.png" and
          digest((REPORTS / receipt["photo"]).read_bytes()) == receipt["photo_sha256"], "foto modificada")
    check(receipt["markers"] == 8 and receipt["state"] == "metal" and receipt["frozen"] is False,
          "alcance de la observacion")
    return files == snapshot["files"]


def verify(folder):
    run = json.loads((REPORTS / "diagnostic.json").read_bytes())
    ledger = json.loads((REPORTS / "boot-cost.json").read_bytes())
    manifest = json.loads((ROOT / "kernel/manifest.json").read_bytes())
    files = {name: digest((folder/name).read_bytes()) for name in ("BOOTX64.EFI", "entry.elf", "limine.conf")}
    check(files == run["files"] == {"BOOTX64.EFI": manifest["bootloader"]["efi_sha256"],
                                   "entry.elf": manifest["visual"]["image_sha256"],
                                   "limine.conf": manifest["visual"]["config_sha256"]}, "archivos distintos")
    check(files["entry.elf"] == ledger["image_sha256"], "contabilidad de otra imagen")
    image = (folder / "entry.elf").read_bytes()
    check(digest(image) == files["entry.elf"], "ELF modificado durante la lectura")
    charges = run["rx_bytes_by_module"]
    costs = account(image, charges)
    for key, value in json.loads(json.dumps(costs)).items():
        check(ledger[key] == value, f"partida incorrecta {key}")
    control, sites = trap_legacy_io(image, costs)
    io = ledger["io_control"]
    check(io["sites"] == sites and io["sha256"] == digest(control) == manifest["diagnostic_io_control_sha256"],
          "control PIC/PIT incorrecto")
    check(io["screenshot_sha256"] == run["result"]["screenshot_sha256"] ==
          digest((REPORTS / "diagnostic.png").read_bytes()), "captura incorrecta")
    check(run["result"]["debug_marker"] == io["debug_marker"] == "KP"
          and run["result"]["pixels"] == [1152]*8 and run["missing_hhdm"]["debug_marker"] == "K!"
          and run["missing_hhdm"]["pixels"] == [1152]+[0]*7, "hitos incompletos")
    rejected = negative(image, charges)
    print(f"GREEN host. {len(rejected)} mutaciones rechazadas. {sum(charges.values())} B RX.")
    print("Coincide con la observacion de 677ffd5." if historical(files)
          else "AMARILLO. Esta imagen requiere nueva observacion fisica.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="carpeta EFI/BMO-X2 que se leera")
    verify(parser.parse_args().folder)
