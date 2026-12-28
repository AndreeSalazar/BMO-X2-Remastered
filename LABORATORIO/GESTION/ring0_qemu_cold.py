"""Repeticion fria de usb16 Q35, mismo ELF sellado, sin METAL."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "QEMU"
sys.path.insert(0, str(ROOT))
from tools.input import usb15, usb16
from tools.platform.platform_contract import require, sha256

KEYS = (("cold_a", "retire"), ("cold_b", "retire"), ("stale_ack", "stale_ack"))


def summarize(row):
    before, after = row["before"], row["after"]
    return {"ids": before["ids"], "ids_final": after["ids"],
            "ready": before["ready"], "done_before": before["done"],
            "done_final": after["done"], "debug_final": after["debug"],
            "generation_initial": before["generation"], "generation_final": after["generation"],
            "closed": after["closed"], "grants_final": after["grants"],
            "receipt": after["receipt"], "passes": after["passes"],
            "saved_clear": after["saved_clear"],
            "reader_sha256": after["reader_sha256"],
            "dma_device": row["dma"]["hardware"]["bdf"]}


def verify(rows):
    require(set(rows) == {x[0] for x in KEYS}, "arranques incompletos")
    require(rows["cold_a"] == rows["cold_b"], "arranques frios con estado semantico distinto")
    for name, row in rows.items():
        require(row["ids"] == row["ids_final"] == list(range(12))
                and row["ready"] == 4095 and row["done_before"] == 0,
                "identidad o estado heredado")
        require(set(row["grants_final"]) == {"domain_handle","tx","rx","cancel_grant","mail"}
                and not any(row["grants_final"].values()), "permiso residual")
        require(row["saved_clear"] is True and row["dma_device"] == "00:05.0", "alcance")
        require(row["debug_final"] == ("K!" if name == "stale_ack" else "KZ"), "resultado")
        if name == "stale_ack":
            require(row["done_final"] & 0x80000000 and row["passes"] == 1,
                    "acuse anterior aceptado")
        else:
            require(row["done_final"] == 8191 and row["passes"] == 2, "barrera incompleta")


def main():
    folder = Path(tempfile.mkdtemp(prefix="cold02-", dir=ROOT/"build/host"))
    print(folder, flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image, labels, files, _ = usb15.build(folder, manifest, "usb16", usb16.LAYOUT)
    reader = manifest["usb16"]["clients"]["reader"]
    rows = {}
    for name, key in KEYS:
        # Cada perfil usa un directorio ESP nuevo, nueva VM y variables UEFI copiadas.
        trial = folder/name
        trial.mkdir()
        row = usb16.trial(trial, image, labels, files, key)
        usb16.verify(row, image, reader, key)
        rows[name] = summarize(row)
        print(name, rows[name]["debug_final"], flush=True)
    verify(rows)
    report = dict(state="qemu", profile="usb16", files=files, image_sha256=sha256(image),
                  cases=rows, metal=False, frozen=False, permissions_metal=[],
                  cross_boot_handle_epoch_verified=False, scope="new_vm_cold_boots_same_elf")
    (folder/"report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="ascii", newline="\n")
    print("GREEN Q35 dos arranques frios y rechazo de acuse previo; mismo ELF, 12 CPU.")


if __name__ == "__main__":
    main()
