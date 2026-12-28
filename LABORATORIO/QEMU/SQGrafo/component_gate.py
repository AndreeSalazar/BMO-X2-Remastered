"""Puerta de maduracion local: verifica evidencia, nunca publica OFICIAL."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "Reports"
TERMINAL = "Mantenimiento/terminal-cabina-migrated-20261228.json"
GRAFITO_REBIND = "Mantenimiento/grafito-cabina-rebind-20261228.json"
GRAFITO = {"grafito-bmo-shell.json","grafito-windows.json","grafito-render-service.json"}
SUITE = "Mantenimiento/redz-suite-20261228.json"
CRATES = ("", "console", "control", "http", "layers", "navigation", "profiles", "routes")
COMPONENTS = {
    "terminal": ("qemu", (TERMINAL,), "Terminal separado, sin NIC ni IPC de red real"),
    "escritorio": ("qemu", ("grafito-bmo-shell.json", "grafito-windows.json",
                            "grafito-render-service.json"), "Shell, ventanas y raster son perfiles separados"),
    "iconos_cursor": ("qemu", ("grafito-bmo-shell.json", "grafito-windows.json"),
                      "Atlas propio; aspecto y eventos comprobados en QEMU"),
    "redz": ("host", (SUITE,), "Rust, Clippy y compilacion no_std de control; no prueba transporte"),
    "redz_control_visita": ("qemu", ("redz-control-guest.json", "redz-navigation-guest.json"),
                           "Contextos y relojes sinteticos; falta canal IPC real"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_under(root, name):
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts or ":" in name or "\\" in name:
        raise ValueError("Ruta fuera del laboratorio: " + name)
    target = root / rel
    if not target.resolve().is_relative_to(root.resolve()) or not target.is_file():
        raise ValueError("Archivo no disponible: " + name)
    return target


def verify_pins(root, pins, normalized=True):
    if not isinstance(pins, dict) or not pins:
        raise ValueError("Faltan huellas de fuentes")
    for name, expected in pins.items():
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Huella invalida: " + name)
        data = file_under(root, name).read_bytes()
        if normalized:
            data = data.replace(b"\r\n", b"\n")
        if sha(data) != expected:
            raise ValueError("Huella desactualizada: " + name)
    return len(pins)


def verify_captures(root, captures, rgb=False):
    # Raster service stores decoded RGB pixels, not PNG container bytes.
    if not rgb:
        return verify_pins(root, captures, normalized=False)
    from PIL import Image
    for name, expected in captures.items():
        with Image.open(file_under(root, name)) as image:
            if image.size != (800,600) or sha(image.convert("RGB").tobytes()) != expected:
                raise ValueError("Pixeles desactualizados: " + name)
    return len(captures)


def revalidated_sources(root,name,report,data):
    """QEMU historic capture + exact host reconstruction, not a new QEMU boot."""
    if name not in GRAFITO:
        return verify_pins(root,data["source_hashes"])
    bridge=json.loads(file_under(root/"Reports",GRAFITO_REBIND).read_bytes())
    if (bridge["state"]!="host_reconstruction" or bridge["metal"] is not False
            or bridge["ring0_integrated_bytes_added"]!=0
            or bridge["verifier_sha256"]!=sha(file_under(root,"tools/desktop/grafito_rebind.py").read_bytes().replace(b"\r\n",b"\n"))):
        raise ValueError("Recibo de reconstruccion invalido")
    evidence=bridge["profiles"][name]
    old=data["source_hashes"]; current=evidence["source_hashes"]
    changed={p for p in old if current.get(p)!=old[p]}
    if (set(old)!=set(current) or changed!={"tools/input/input_contract.py"}
            or evidence["changed_sources"]!=sorted(changed)
            or evidence["evidence_sha256"]!=sha(report.read_bytes().replace(b"\r\n",b"\n"))
            or evidence["image_sha256"]!=data["image_sha256"]
            or evidence["repeat"] is not True or evidence["qemu_boot_executed"] is not False):
        raise ValueError("La reconstruccion no acredita la misma imagen")
    verify_pins(root,evidence["dependencies"],normalized=False)
    return verify_pins(root,current)


def inspect(root, name, state):
    report = file_under(root / "Reports", name)
    data = json.loads(report.read_bytes())
    if data.get("state") != state or data.get("metal") is not False:
        raise ValueError("Estado fuera del laboratorio: " + name)
    if data.get("ring0_integrated_bytes_added") != 0:
        raise ValueError("Cambio CORE no admitido: " + name)
    count = revalidated_sources(root,name,report,data)
    deps = data.get("dependencies")
    if deps is not None:
        verify_pins(root, deps, normalized=False)
    captures = data.get("captures", data.get("receipts", {}).get("captures", {}))
    if captures:
        verify_captures(root / "Reports", captures, rgb=name=="grafito-render-service.json")
    if name == TERMINAL:
        if (data.get("network") is not False or data.get("repeat") is not True
                or not deps or len(captures) != 4
                or set(data["receipts"]) != {"initial","permit","invalid","block",
                                             "network","permissions","verify","again","revoke"}):
            raise ValueError("Prueba Terminal incompleta")
    if name == SUITE:
        rows = data.get("crates", {})
        if (set(rows) != set(CRATES) or data.get("bare_metal_compile") != "pass"
                or any(row["tests"] <= 0 or row["clippy"] != "pass" for row in rows.values())):
            raise ValueError("Suite REDZ incompleta")
    return {"report": name, "sha256": sha(report.read_bytes().replace(b"\r\n", b"\n")),
            "sources": count, "dependencies": len(deps or {}), "captures": len(captures),
            "host_reconstruction": name in GRAFITO}


def gate(root=ROOT):
    result = {}
    for name, (state, reports, scope) in COMPONENTS.items():
        try:
            evidence = [inspect(root, path, state) for path in reports]
            row = {"state": state, "evidence_current": True, "evidence": evidence}
        except (ValueError, KeyError, TypeError, OSError) as exc:
            row = {"state": "review", "evidence_current": False, "error": str(exc)}
        result[name] = {**row, "scope": scope, "official_admitted": False,
                        "pending": "integracion y prueba fisica del mismo ELF"}
    return result


def test_redz():
    """Ejecuta Rust offline con cache unico y entrega un recibo nuevo."""
    target = ROOT / "build/cache/redz-suite"
    if target.resolve() != target:
        raise ValueError("Cache externo")
    env = dict(os.environ, CARGO_TARGET_DIR=str(target))
    rows = {}
    for part in CRATES:
        manifest = ROOT / "REDZ" / part / "Cargo.toml"
        args = ["--manifest-path", str(manifest), "--locked", "--offline", "--quiet"]
        raw = subprocess.check_output(["cargo","test",*args], cwd=ROOT, env=env, text=True)
        passed = sum(map(int,re.findall(r"test result: ok\. (\d+) passed;",raw)))
        if passed <= 0:
            raise ValueError("Sin pruebas: " + part)
        subprocess.run(["cargo","clippy",*args,"--all-targets","--","-D","warnings"],
                       cwd=ROOT,env=env,check=True)
        rows[part] = {"tests":passed,"clippy":"pass"}
    subprocess.run(["cargo","build","--manifest-path","REDZ/control/Cargo.toml","--locked",
                    "--offline","--target","x86_64-unknown-none","--lib","--quiet"],
                   cwd=ROOT,env=env,check=True)
    paths = subprocess.check_output(["git","ls-files","-z","REDZ"],cwd=ROOT).decode().split("\0")
    pins = {n:sha(file_under(ROOT,n).read_bytes().replace(b"\r\n",b"\n")) for n in paths if n}
    record = {"state":"host","metal":False,"network":False,"ring0_integrated_bytes_added":0,
              "suite_version":(ROOT/"REDZ/VERSION").read_text().strip(),
              "rustc":subprocess.check_output(["rustc","--version"],text=True).strip(),
              "crates":rows,"bare_metal_compile":"pass","source_hashes":pins}
    folder = Path(tempfile.mkdtemp(prefix="redz-suite-",dir=ROOT/"build/host"))
    path = folder/"redz-suite.json"
    path.write_text(json.dumps(record,indent=2)+"\n","ascii",newline="\n")
    print(path)
    print("GREEN REDZ",sum(row["tests"] for row in rows.values()),"tests",len(rows),"crates")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-redz",action="store_true",help="Generar recibo HOST nuevo en build")
    args = parser.parse_args()
    if args.test_redz:
        test_redz()
        return
    result = gate()
    print(json.dumps(result,indent=2,ensure_ascii=True))
    if any(not x["evidence_current"] for x in result.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
