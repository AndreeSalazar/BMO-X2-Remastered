"""Auditoria de composicion y admision; no mueve ni concede recursos."""
import collections
import json
from pathlib import Path
from gestionar import ROOT, audit, git_files

QEMU = ROOT / "LABORATORIO/QEMU"
CODE = {".rs", ".asm", ".inc", ".c", ".h", ".cpp", ".hpp", ".ld"}
PREFIX = "LABORATORIO/QEMU/"
AREAS = ("kernel", "ring3", "REDZ")


def composition(names):
    rows = collections.defaultdict(lambda: {"files": 0, "sources": 0, "lines": 0})
    for name in names:
        area = next((a for a in (*AREAS,"tools","Reports","Doc","SQGrafo")
                     if name.startswith(PREFIX+a+"/")), "other")
        row = rows[area]
        row["files"] += 1
        path = ROOT / name
        if area in AREAS and path.suffix.lower() in CODE:
            row["sources"] += 1
            row["lines"] += len(path.read_bytes().splitlines())
    total = sum(rows[a]["lines"] for a in AREAS)
    if total <= 0: raise ValueError("No source lines")
    for a in rows:
        rows[a]["share_all_files"] = round(rows[a]["files"]*100/len(names),2)
        if a in AREAS:
            rows[a]["share_guest_lines"] = round(rows[a]["lines"]*100/total,2)
    return dict(rows),total


def main():
    graph = audit()
    names = git_files()
    rows,total = composition(names)
    lock = json.loads((QEMU/"sources.lock.json").read_bytes())
    closure = json.loads((QEMU/"Reports/closure.json").read_bytes())
    if lock["image_sha256"] != closure["image_sha256"]:
        raise ValueError("Different unified images")
    result = {
        "revision": graph["revision"], "git_files": len(names),
        "super_grafo_indexed": graph["indexados"], "areas": rows, "guest_lines": total,
        "ring3_with_redz_share_lines": round(100*(rows["ring3"]["lines"]+rows["REDZ"]["lines"])/total,2),
        "unified": {"qemu_cases": closure["qemu_cases"], "image_sha256": lock["image_sha256"],
                    "source_counts": {k:len(v) for k,v in lock["sources"].items()},
                    "installable": lock["installable"], "metal_blockers": closure["blockers"]},
        "measurement": "physical lines of tracked source extensions including test code in three source trees; not runtime or maturity",
    }
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
