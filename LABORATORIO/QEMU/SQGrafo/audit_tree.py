"""Inventario reproducible de BMO. No elimina ni mueve archivos."""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
PREFIX = "LABORATORIO/QEMU/"
AREAS = (
    ("Metal y sondas", r"^(metal|arena19|active20|gsi18|ryzen)(-|\d|\.|$)"),
    ("CPU y MASTER", r"^(amd|cpu02|smt02|combo02|group02|group-claim02|route02)(-|\.|$)"),
    ("Consola y REDZ", r"^(redz|red)(-|\.|$)"),
    ("Grafito y escritorio", r"^(grafito|desktop|apps|cabina|live|workspaces|breeze)(-|\.|$)"),
    ("DOOM y audio", r"^(doom|audio)(-|\.|$)"),
    ("Arranque, memoria y contratos", r"^(ring0|boot|core|closure|phase|advances|retirement|resources|flush|parked|unified|services|diagnostic|topology|dte|platform|acpi|pci)(-|\d|\.|$)"),
    ("Dispositivos y entrada", r"^(usb|input|ring3|quarantine)(-|\d|\.|$)"),
    ("Mantenimiento y herramientas", r"^(maintenance|toolchain)(-|\.|$)"),
)


def area(name):
    return next((label for label, pattern in AREAS if re.search(pattern, name)),
                "Otros recibos (revisar)")


def reparse(s):
    return stat.S_ISLNK(s.st_mode) or bool(
        getattr(s, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024))


def tracked(root):
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [p for p in raw.decode("utf-8").split("\0") if p]


def inventory(root, paths, depth=1):
    if not 1 <= depth <= 4:
        raise ValueError("Profundidad fuera de rango (1..4)")
    result = collections.defaultdict(lambda: {"files": 0, "bytes": 0})
    unavailable = []
    for name in paths:
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Ruta Git fuera de raiz")
        path = root / rel
        try:
            info = path.lstat()
            if reparse(info) or not stat.S_ISREG(info.st_mode):
                raise ValueError("No es archivo regular")
        except (OSError, ValueError):
            unavailable.append(name)
            continue
        group = "/".join(rel.parts[:-1][:depth]) if len(rel.parts) > 1 else "(raiz)"
        result[group]["files"] += 1
        result[group]["bytes"] += info.st_size
    return {"tracked": len(paths), "groups": dict(sorted(result.items())),
            "unavailable": unavailable,
            "bytes": sum(v["bytes"] for v in result.values())}


def layout_issues(paths):
    """Reglas de gestion HOST; no impone cambios a las fuentes soberanas."""
    errors = []
    critical = {
        "OFICIAL/README.md",
        "OFICIAL/metal.lock.json",
        "OFICIAL/ARRANQUE_PRINCIPAL.md",
        "LABORATORIO/QEMU/sources.lock.json",
        "OFICIAL/verify.py",
        "Doc/Mantenimiento/README.md",
        "Doc/Mantenimiento/MADURACION.md",
        "Doc/Mantenimiento/AUDITORIA-CARPETAS.md",
        "Reports/README.md",
        "SQGrafo/tests/__init__.py",
    }
    known = set(paths)
    critical = {n if n.startswith(("OFICIAL/",PREFIX)) else PREFIX+n for n in critical}
    for n in sorted(known):
        if n.split("/",1)[0] in ("kernel","ring3","REDZ","tools","Doc","Reports","Sistema","SQGrafo","Actualizaciones","third_party","build"):
            errors.append(f"Taller fuera de laboratorio: {n}")
    errors.extend(f"Falta {name}" for name in sorted(critical - known))
    for full in sorted(known):
        if not full.startswith(PREFIX):
            continue
        name = full.removeprefix(PREFIX)
        rel = Path(name)
        if len(rel.parts) == 2 and rel.parts[0] == "SQGrafo" and rel.name.startswith("test_"):
            errors.append(f"Test fuera de SQGrafo/tests: {name}")
        if name.startswith("Reports/maintenance-") and name.endswith(".json"):
            errors.append(f"Recibo fuera de Reports/Mantenimiento: {name}")
        if name in ("Doc/Arquitectura/MADURACION.md", "Doc/Arquitectura/AUDITORIA-CARPETAS.md"):
            errors.append(f"Gestion fuera de Doc/Mantenimiento: {name}")
        if rel.parts and rel.parts[0] in ("build", ".git"):
            errors.append(f"Salida generada versionada: {name}")
    return errors


def build_inventory(root):
    result = collections.defaultdict(lambda: {"files": 0, "bytes": 0})
    skipped = []
    base = root / "build"
    if not base.exists():
        return {"groups": {}, "skipped": []}
    if reparse(base.lstat()):
        raise ValueError("build es un enlace")
    pending = [(base, None)]
    while pending:
        directory, family = pending.pop()
        try:
            with os.scandir(directory) as entries:
                for e in entries:
                    s = e.stat(follow_symlinks=False)
                    name = family or e.name
                    if reparse(s):
                        skipped.append(str(Path(e.path).relative_to(base)))
                    elif stat.S_ISDIR(s.st_mode):
                        pending.append((Path(e.path), name))
                    elif stat.S_ISREG(s.st_mode):
                        result[name]["files"] += 1
                        result[name]["bytes"] += s.st_size
        except OSError:
            skipped.append(str(directory.relative_to(base)))
    return {"groups": dict(sorted(result.items())), "skipped": skipped,
            "files": sum(v["files"] for v in result.values()),
            "bytes": sum(v["bytes"] for v in result.values())}


def report_index(paths):
    reports = collections.defaultdict(list)
    for name in sorted(paths):
        if name.startswith("Reports/") and Path(name).suffix.lower() in {".json", ".png", ".jpg"}:
            reports[area(Path(name).name)].append(name.removeprefix("Reports/"))
    lines = ["# Catalogo de evidencias BMO-X2_R", "",
             "Indice generado con `python -B -m SQGrafo.audit_tree --index`.",
             "Las rutas de evidencia permanecen estables. Una captura no certifica METAL.",
             "Consultar el estado y la huella dentro de cada informe.",
             "", f"Recibos e imagenes registrados: **{sum(map(len, reports.values()))}**.", ""]
    for label, names in sorted(reports.items()):
        lines += [f"## {label} ({len(names)})", ""]
        lines += [f"- [{name}]({quote(name, safe='/')})" for name in names]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Medir artefactos generados")
    parser.add_argument("--graph", action="store_true", help="Consultar SUPER GRAFO con memoria BMO")
    parser.add_argument("--index", action="store_true", help="Emitir catalogo Markdown")
    parser.add_argument("--depth", type=int, choices=range(1,5), default=1, help="Profundidad de carpetas 1..4")
    parser.add_argument("--layout", action="store_true", help="Verificar separacion de gestion")
    args = parser.parse_args()
    paths = tracked(ROOT)
    if args.index:
        print(report_index(paths), end="")
        return
    result = inventory(ROOT, paths, args.depth)
    if args.layout:
        result["layout_issues"] = layout_issues(tracked(REPO))
    result["revision"] = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if args.build:
        result["build"] = build_inventory(ROOT)
    if args.graph:
        from SQGrafo.sync import query
        result["graph"] = query("resumen")
        g = query("fantasmas", limite=10)
        result["ghosts"] = {"git": g["git"], "candidatos": g["candidatos_revision"],
                            "dias_minimos": g["dias_minimos"]}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    if args.layout and result["layout_issues"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
