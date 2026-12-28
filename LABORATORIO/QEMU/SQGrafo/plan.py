"""Plan de trabajo de Ring 0 y revision de enlaces. Solo lectura."""
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
STAGES = {
    "0.2": ("madt_single_bsp", "pci_group"),
    "0.3": ("rid_and_dte", "dma_and_drain"),
    "0.4": ("irq_delivery",),
    "1.0": ("integrated_metal_cases",),
}


def roadmap(report, image):
    if (report["profile"] != "unified" or report["image_sha256"] != image
            or report["target"] != "1.0"):
        raise ValueError("El cierre no corresponde al candidato")
    pending = report["blockers"]
    known = {key for keys in STAGES.values() for key in keys}
    if not isinstance(pending, list) or len(set(pending)) != len(pending) or set(pending)-known:
        raise ValueError("Bloqueos inesperados o repetidos")
    stages = {v:[k for k in keys if k in pending] for v,keys in STAGES.items()}
    if report["frozen"] and (pending or report["state"] not in ("metal","congelado")):
        raise ValueError("Congelacion incompatible con la evidencia")
    return dict(version=report["version"], target=report["target"], state=report["state"],
                next=next((v for v,keys in stages.items() if keys),None), pending=stages)


def current():
    report = json.loads((ROOT/"Reports/closure.json").read_bytes())
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    return roadmap(report,manifest["unified"]["image_sha256"])


def audit(root):
    # Solo enlaces relativos en linea. No seguir referencias historicas externas.
    paths = subprocess.check_output(["git","ls-files","-co","--exclude-standard","-z"],
                                    cwd=root).decode("utf8").split("\0")
    tracked = set(paths)-{""}
    missing = []
    external = 0
    for name in sorted(tracked):
        if not name.endswith(".md"):
            continue
        doc = root/name
        for n,line in enumerate(doc.read_text("utf8").splitlines(),1):
            for raw in re.findall(r"\]\(([^)]+)\)",line):
                target = unquote(raw.split("#")[0])
                if not target or ":" in target:
                    continue
                # Cuatro referencias externas de contratos sellados tienen
                # su origen anterior al traslado. No modificar el contrato.
                legacy = {
                    "Doc/INVOKE.md": ("../../BMO/README.md",
                        "../../BMO/Ultra_kernel_x86-64/kernel/src/ring0/task/autoridad.rs"),
                    "Doc/Rule-RING0.md": ("../../BMO-X2/Reports/ring0-inventory.json",),
                    "Doc/Dispositivos/DRIVERS-RING3.md": ("../../../BMO-X2/contracts/DRIVER-SERVICES.md",),
                }
                if (doc.is_relative_to(ROOT) and
                        target in legacy.get(doc.relative_to(ROOT).as_posix(), ())):
                    target = "../../"+target
                path = (doc.parent/target).resolve()
                if not path.is_relative_to(root):
                    external += 1
                elif not path.is_dir() and (not path.is_file() or path.relative_to(root).as_posix() not in tracked):
                    missing.append(f"{name}:{n} -> {target}")
    return missing,external


if __name__=="__main__":
    if __package__:
        from . import progress
        from .budget import show
    else:
        import progress
        from budget import show
    state = current()
    print("Ring 0",state["version"],state["state"],"Objetivo",state["target"])
    print("Siguiente corte con trabajo pendiente",state["next"] or "revisar cierre")
    for version,keys in state["pending"].items():
        print(version,", ".join(keys) or "sin bloqueos registrados")
    progress.show(progress.check())
    show()
    errors,count = audit(ROOT)
    print("Enlaces locales rotos",len(errors),"Referencias fuera del arbol",count)
    if errors:
        raise SystemExit("\n".join(errors))
