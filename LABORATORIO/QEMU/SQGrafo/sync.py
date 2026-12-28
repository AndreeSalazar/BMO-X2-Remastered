"""Continuidad local de BMO-X2_R. Solo HOST, sin tocar Reports."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime, timezone

if __package__:
    from . import impact, progress
    from .plan import roadmap
else:
    import impact
    import progress
    from plan import roadmap

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
STORE = REPO.parent / "SQGrafo" / "BMO-X2_R"
TARGET = REPO.parent / "SUPER GRAFO" / "ultra-carpetas" / "target"


def query(name, **options):
    exe = next((p for p in (TARGET/"release/ultra-carpetas.exe",
                            TARGET/"portable/SUPER-GRAFO.exe") if p.is_file()), None)
    if not exe:
        raise FileNotFoundError("Falta SUPER GRAFO en " + str(TARGET))
    if "SUPER_GRAFO_SIN_MEMORIA" in os.environ:
        raise RuntimeError("Memoria desactivada por el entorno")
    env = dict(os.environ, SUPER_GRAFO_MEMORIA_DIR=str(STORE/"memoria"),
               ULTRA_CACHE_DIR=str(STORE/"cache"))
    args = [exe, "--consulta", name, ROOT]
    if options:
        args.append(json.dumps(options, ensure_ascii=False))
    raw = subprocess.check_output(args, cwd=ROOT, env=env, timeout=60)
    result = json.loads(raw)
    if result.get("error") or result.get("recortado") and name in ("resumen", "fallos"):
        raise ValueError(f"Consulta incompleta: {name}")
    return result


def save(data):
    if any(data["resumen"][k] for k in ("indice_recortado", "analisis_recortado")):
        raise ValueError("Indice parcial. Se conserva el ultimo informe")
    with tempfile.NamedTemporaryFile(dir=STORE, delete=False) as f:
        tmp = Path(f.name)
        f.write((json.dumps(data, indent=2, ensure_ascii=True)+"\n").encode("ascii"))
    try:
        tmp.replace(STORE/"estado.json")
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--next", metavar="PASO")
    parser.add_argument("--path", help="Ruta relativa del paso")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--init-groups",action="store_true",help="Crear solo los planes de impacto ausentes")
    args = parser.parse_args()
    if args.path and not args.next:
        parser.error("--path requiere --next")
    STORE.mkdir(parents=True, exist_ok=True)
    if args.next:
        query("recordar", clave="siguiente", tipo="paso", texto=args.next,
              **({"ruta": args.path} if args.path else {}))
    resume = query("retomar")
    if resume["proyecto"]["parcial"]:
        raise ValueError("Proyecto parcial")
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT).strip()
    closure = json.loads((ROOT/"Reports/closure.json").read_bytes())
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    plan = roadmap(closure,manifest["unified"]["image_sha256"])
    try:
        plan["advances"] = progress.check()
    except (OSError,ValueError,KeyError,TypeError) as exc:
        plan["advances_error"] = str(exc)
    try:
        plan["impact"] = impact.collect(query,args.init_groups)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        # La edicion portable anterior no ofrece grupos. Mantener el cierre.
        if args.init_groups:
            raise
        plan["impact_error"] = str(exc)
    save(dict(plan=plan,utc=datetime.now(timezone.utc).isoformat(),
              commit=git("rev-parse","HEAD").decode("ascii"),
              cambios_locales=bool(git("status","--porcelain")),
              retomar=resume, resumen=query("resumen"), fallos=query("fallos"),
              cierre_registrado={k:closure[k] for k in
                  ("state","profile","image_sha256","blockers","code_free","critical_free")}))
    if not args.quiet:
        print(json.dumps(resume, indent=2, ensure_ascii=True))
        print("Ring 0",plan["version"],plan["state"],"Siguiente corte",plan["next"] or "revisar")
        if "advances_error" in plan:
            print("Revisar avances",plan["advances_error"])
        else:
            progress.show(plan["advances"])
        if "impact_error" in plan:
            print("Grupos sin cotejar",plan["impact_error"])
        else:
            impact.show(plan["impact"])
        print(STORE/"estado.json")


if __name__ == "__main__":
    main()
