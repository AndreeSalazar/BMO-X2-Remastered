"""Campana Ring 0: QEMU antes de METAL, sin promocion automatica.

Cada banco verifica sus propios ELF y controles. Este coordinador registra
alcance, huellas y resultados independientes; nunca fusiona sus permisos.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / "QEMU"
HOST = ROOT / "build" / "host"
REPORTS = ROOT / "Reports"
REFERENCE = {
    "active20": ("active20", "active20.json", "report.json"),
    "usb16": ("usb16", "usb16.json", "report.json"),
    "group02": ("usb16", "group02.json", "report.json"),
    "arena19": ("arena19", "arena19.json", "report.json"),
    "usb13": ("usb13", "usb13.json", "report.json"),
    "core_retire": ("usb13", "core-retire.json", "report.json"),
    "route02": ("usb16", "route02.json", "report.json"),
    "unified_bench": (None, "unified.json", "unified.json"),
    "cpu02": ("usb16", "cpu02.json", "report.json"),
    "smt02": ("usb16", "smt02.json", "report.json"),
    "gsi18": (None, "gsi18.json", "report.json"),
    "cold02": ("usb16", "usb16.json", "report.json"),
}
LANES = [
    ("sonda20", ("active20",), "observacion Rust CPL3 y bajas; no PCI concedido"),
    ("cpu12", ("usb16", "cpu02", "smt02"), "12 vCPU Q35, retirada y acuses por CPU/SMT"),
    ("pci", ("group02", "usb16"), "inventario/denegacion de ramas, xHCI virtual directo"),
    ("rid_dte", ("arena19", "usb13"), "arena denegada y tabla del dispositivo Q35; perfiles separados"),
    ("dma", ("usb13",), "transferencia y rechazo DMA en banco virtual"),
    ("retirada", ("core_retire", "usb16"), "retirada local y remota, recibos y reapertura"),
    ("irq_wait", ("route02", "gsi18", "unified_bench"), "rutas inventariadas y servicio virtual; GSI18 no entrega"),
    ("integracion", ("unified_bench", "usb16", "cold02"), "unified y usb16 separados; no ELF fisico integrado"),
]
FROZEN = ("kernel/manifest.json", "sources.lock.json", "Reports/closure.json")
BLOCKERS = ["madt_single_bsp", "pci_group", "rid_and_dte", "dma_and_drain",
            "irq_delivery", "integrated_metal_cases"]


def require(value, message):
    if not value:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return digest(path.read_bytes())


def digest(blob):
    return hashlib.sha256(blob.replace(b"\r\n", b"\n")).hexdigest()


def base():
    return {name: sha(ROOT / name) for name in FROZEN}


def identity(row):
    return row.get("pin", {}).get("sha256") or row.get("image_sha256") or row.get("files", {}).get("entry.elf")


def keys(row, field):
    value = row.get(field, {})
    return sorted(value) if isinstance(value, (dict, list)) else []


def validate(name, row, past):
    profile, _, _ = REFERENCE[name]
    require(row.get("state") == "qemu", "entorno incorrecto")
    if profile is not None:
        require(row.get("profile") == profile, "perfil incorrecto")
    for field in ("metal", "frozen", "physical_boot_verified", "exclusive"):
        require(row.get(field, False) is False, "promocion fuera de alcance: " + field)
    for field in ("permissions_metal",):
        require(row.get(field, []) == [], "permiso METAL inesperado")
    if name == "cold02":
        import ring0_qemu_cold as cold
        require(row.get("scope") == "new_vm_cold_boots_same_elf"
                and row.get("cross_boot_handle_epoch_verified") is False, "alcance frio")
        require(identity(row) == identity(past) and row.get("files") == past["files"], "ELF frio")
        cold.verify(row["cases"])
        require(row["cases"]["cold_a"] == cold.summarize(past["cases"]["retire"])
                and row["cases"]["stale_ack"] == cold.summarize(past["cases"]["stale_ack"]), "resultado frio")
        return dict(profile="usb16", image=identity(row), cases=3, denied=0, negative_cases=1, controls=0)
    for field in ("cases", "denied"):
        require(keys(row, field) == keys(past, field), "casos incompletos: " + field)
    require(identity(row) == identity(past), "ELF base distinto")
    for field in ("code_bytes", "kernel_bytes", "critical_bytes", "data_bytes", "files"):
        if field in past:
            require(row.get(field) == past[field], "identidad/cuota distinta: " + field)
    if name == "unified_bench":
        require(len(row.get("captures", {})) == 2, "capturas ausentes")
    if name == "arena19":
        require(row.get("programmed") is False and row.get("drain_verified") is False,
                "reserva no equivale a DMA")
    if name == "active20":
        require(row.get("programmed") is False and row.get("isolated") is False,
                "observacion no concede propiedad")
    if name != "core_retire":
        require(len(row.get("cases", {})) > 0, "sin casos")
    if "rejected" in past:
        require(keys(row, "rejected") == keys(past, "rejected"), "controles distintos")
    for key, case in row.get("cases", {}).items():
        old = past["cases"][key]
        for field in ("image_sha256", "sha256", "debug"):
            if field in old:
                require(case.get(field) == old[field], "caso distinto: " + key + "/" + field)
    return dict(profile=row.get("profile", "unified"), image=identity(row),
                cases=len(row.get("cases", {})) or int("run" in row),
                denied=len(row.get("denied", {})), controls=len(row.get("rejected", [])))


def path_for(name, folder):
    folder = folder.resolve()
    require(folder.parent == HOST.resolve(), "directorio fuera de build/host")
    require(folder.is_dir(), "corrida ausente")
    path = folder / REFERENCE[name][2]
    require(path.is_file() and path.resolve().parent == folder, "informe ausente o externo")
    return path


def collect(name, folder, destination):
    path = path_for(name, folder)
    old = REPORTS / REFERENCE[name][1]
    row = read(path)
    stats = validate(name, row, read(old))
    raw = path.read_bytes()
    target = destination / (name + ".json")
    require(not target.exists(), "recibo ya registrado")
    target.write_bytes(raw)
    return dict(**stats, report=target.name, sha256=digest(raw),
                reference=old.name, reference_sha256=sha(old), source=folder.name, origin="adopted_lab_receipt")


def summary(rows):
    return [{"lane": name, "scope": scope, "banks": list(banks),
             "qemu_candidate": "verified_in_separate_profiles" if all(
                 x in rows for x in banks) else "pending",
             "metal": "not_tested"}
            for name, banks, scope in LANES]


def execute(name, destination):
    # Sin --record: los bancos originales conservan sus recibos historicos.
    command = [sys.executable, "-B", str(Path(__file__).with_name("ring0_qemu_cold.py"))] if name == "cold02" else [sys.executable, "-B", "-m", "tools", name]
    output = destination / (name + ".log")
    attempt = 1
    while output.exists():
        attempt += 1
        output = destination / (name + f".retry-{attempt}.log")
    folder = None
    with output.open("w", encoding="utf-8", newline="\n") as log:
        with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace") as process:
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                if folder is None:
                    candidate = Path(line.strip())
                    if candidate.is_absolute() and candidate.parent == HOST:
                        folder = candidate
            code = process.wait()
    require(code == 0 and folder is not None, "banco no aprobado: " + name)
    row = collect(name, folder, destination)
    row["origin"] = "coordinator_fresh_run"
    row["log"] = output.name
    row["log_sha256"] = sha(output)
    return row


def save(destination, rows, initial, failures):
    require(base() == initial, "base sellada cambio durante la campana")
    require(read(REPORTS / "closure.json")["blockers"] == BLOCKERS, "bloqueos fisicos cambiaron")
    out = dict(schema=1, hash_encoding="utf8_lf", base=initial, reports=rows, failures=failures,
               lanes=summary(rows), physical_blockers=BLOCKERS, frozen=False,
               metal_executed=False, integrated_metal=False)
    path = destination / "campaign.json"
    path.write_text(json.dumps(out, indent=2)+"\n", encoding="ascii", newline="\n")
    return out


def review(destination):
    campaign = read(destination / "campaign.json")
    require(campaign.get("hash_encoding") == "utf8_lf", "formato de huella")
    require(campaign["base"] == base(), "referencia modificada")
    require(campaign["metal_executed"] is False and campaign["frozen"] is False
            and campaign["integrated_metal"] is False
            and campaign["physical_blockers"] == BLOCKERS, "promocion manual")
    for name, row in campaign["reports"].items():
        path = destination / (name + ".json")
        old = REPORTS / REFERENCE[name][1]
        require(row["report"] == path.name and sha(path) == row["sha256"]
                and sha(old) == row["reference_sha256"], "recibo sustituido")
        for k, v in validate(name, read(path), read(old)).items():
            require(row[k] == v, "resumen alterado")
        if "log" in row:
            require(Path(row["log"]).name == row["log"] and row["log"].startswith(name+".") and row["log"].endswith(".log") and sha(destination / row["log"]) == row["log_sha256"],
                    "log distinto")
    require(campaign["lanes"] == summary(campaign["reports"]), "carriles alterados")
    return campaign


class ScopeTests(unittest.TestCase):
    def test_legacy_scope(self):
        for name, (_, file, _) in REFERENCE.items():
            good = read(REPORTS / file)
            if name != "cold02":
                validate(name, good, good)

    def test_wrong_scope(self):
        good = read(REPORTS / "active20.json")
        for field, value in (("state", "metal"), ("physical_boot_verified", True),
                             ("exclusive", True), ("permissions_metal", ["x"]),
                             ("programmed", True), ("cases", {})):
            bad = dict(good, **{field: value})
            with self.assertRaises(ValueError):
                validate("active20", bad, good)

    def test_incomplete(self):
        rows = summary({"active20": {}})
        self.assertEqual(rows[0]["qemu_candidate"], "verified_in_separate_profiles")
        self.assertTrue(all(x["metal"] == "not_tested" for x in rows))
        self.assertTrue(all(x["qemu_candidate"] == "pending" for x in rows[1:]))

    def test_cold_scope(self):
        import ring0_qemu_cold as cold
        past = read(REPORTS / "usb16.json")
        a = cold.summarize(past["cases"]["retire"])
        b = cold.summarize(past["cases"]["stale_ack"])
        row = dict(state="qemu", profile="usb16", files=past["files"], image_sha256=identity(past),
                   cases={"cold_a": a, "cold_b": a, "stale_ack": b},
                   cross_boot_handle_epoch_verified=False, scope="new_vm_cold_boots_same_elf")
        validate("cold02", row, past)
        for bad in (dict(row, cross_boot_handle_epoch_verified=True),
                    dict(row, cases=dict(row["cases"], cold_b=dict(a, done_final=0))),
                    dict(row, cases=dict(row["cases"], stale_ack=a))):
            with self.assertRaises(ValueError):
                validate("cold02", bad, past)
    def test_external(self):
        with self.assertRaises(ValueError):
            path_for("active20", ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--self-test", action="store_true")
    modes.add_argument("--run", nargs="*", choices=REFERENCE)
    modes.add_argument("--review", type=Path)
    modes.add_argument("--collect", nargs=2, action="append", metavar=("BANK", "FOLDER"))
    parser.add_argument("--campaign", type=Path)
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(summary({}), indent=2))
        return
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ScopeTests))
        raise SystemExit(not result.wasSuccessful())
    if args.review:
        print(json.dumps(review(args.review.resolve())["lanes"], indent=2))
        return
    initial = base()
    if args.campaign:
        destination = args.campaign.resolve()
        require(destination.parent == (REPORTS / "Mantenimiento").resolve(), "destino fuera del taller")
        previous = review(destination)
        rows, failures = previous["reports"], previous["failures"]
    else:
        destination = Path(tempfile.mkdtemp(prefix="ring0-qemu-", dir=REPORTS / "Mantenimiento"))
        rows, failures = {}, {}
    print(destination, flush=True)
    todo = args.run if args.run is not None else [name for name, _ in args.collect]
    if args.run == []:
        todo = [name for name in REFERENCE if name not in rows]
    for name in todo:
        require(name in REFERENCE and name not in rows, "banco desconocido o repetido")
        try:
            rows[name] = execute(name, destination) if args.run is not None else collect(
                name, Path(dict(args.collect)[name]).resolve(), destination)
            failures.pop(name, None)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            failures[name] = str(exc)
            print("ROJO QEMU", name, exc, flush=True)
        save(destination, rows, initial, failures)
    print(json.dumps(summary(rows), indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
