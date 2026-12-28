"""Guardian documental de carriles. No concede recursos ni cambia fuentes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from collections import Counter

ROOT=Path(__file__).resolve().parents[2]
QEMU=ROOT/"LABORATORIO/QEMU"
CATALOG=QEMU/"SQGrafo/carriles-ring0.json"
SUFFIXES={".asm",".inc",".ld",".rs",".c",".h",".cpp",".hpp"}
COLORS={"ROJO","AMARILLO","VERDE"}
COSTS={"NADA","TAREA","APARATO","DATO","MAQUINA","PUERTA"}
RISKS={"AJENO","ESPEJO","SILENCIO","RELOJ","UNICO"}
SCOPES={"supervisor_o_frontera","enlace_perfil","mixto_supervisor_CPL3","CPL3_en_arbol_kernel"}
CONSUMPTION={"NADA_ESTATICO","NADA","APAGA","APARATO","LATE","POR_ACREDITAR"}
HINTS={"HLT","POLL","MMIO_PORT_MSRS","TSC"}


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def tracked():
    names=subprocess.check_output(["git","ls-files","-z"],cwd=ROOT).decode().split("\0")
    prefix="LABORATORIO/QEMU/"
    return {n[len(prefix):] for n in names if n.startswith(prefix+"kernel/") and Path(n).suffix.lower() in SUFFIXES}


def verify(data, names, active, read_hash, freeze=False):
    if data.get("schema")!=1 or not isinstance(data.get("records"),list):
        raise ValueError("Catalogo de carriles invalido")
    rows=data["records"]
    seen=set()
    for row in rows:
        p=row["path"]
        if p not in names or p in seen:raise ValueError("Ruta ajena o repetida: "+p)
        seen.add(p)
        if row["scope"] not in SCOPES or row["carril"] not in COLORS or row["cuesta"] not in COSTS:
            raise ValueError("Carril/coste/ambito invalido: "+p)
        risk=row["riesgo"]
        if not risk or len(set(risk))!=len(risk) or not set(risk)<=RISKS:
            raise ValueError("Riesgo invalido: "+p)
        if len(row["motivo"].strip())<20 or not row["family"].strip():
            raise ValueError("Motivo o familia ausente: "+p)
        if row["consumo"] not in CONSUMPTION or not set(row["execution_hints"])<=HINTS:
            raise ValueError("Consumo invalido: "+p)
        if row["scope"]=="enlace_perfil" and row["carril"]!="ROJO":
            raise ValueError("Enlace no puede perder carril critico: "+p)
        if row["cuesta"] in {"MAQUINA","PUERTA"} and row["carril"]!="ROJO":
            raise ValueError("Autoridad sin carril rojo: "+p)
        if row["unified"]!=(p in active) or row["evidence_color"]!=("VERDE_QEMU_PERFIL" if p in active else "POR_PERFIL"):
            raise ValueError("Clausura/evidencia incorrecta: "+p)
        if row["sha256"]!=read_hash(p):
            raise ValueError("Huella cambiada: revisar carril y consumidores antes de registrar "+p)
        if row["cycles_per_op"] is not None or row["frequency_per_second"] is not None:
            raise ValueError("Medida futura exige recibo separado; no asignar cifras en este catalogo: "+p)
    if seen!=names:raise ValueError("Fuentes sin carril: "+", ".join(sorted(names-seen)))
    summary={"sources":len(rows),"classified":len(seen),"colors":dict(Counter(r["carril"] for r in rows)),
             "unified_sources":len(active),"scope":dict(Counter(r["scope"] for r in rows)),
             "consumption_pending":sum(r["consumo"]=="POR_ACREDITAR" for r in rows),
             "cycle_measurements":0,"frozen":False,
             "note":"Clasificacion inicial conservadora; evidencia y riesgo independientes."}
    if freeze:
        raise ValueError("No congelable: consumo y medidas por caminos pendientes; cierre METAL separado")
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze",action="store_true")
    a=ap.parse_args()
    try:
        data=json.loads(CATALOG.read_bytes())
        lock=json.loads((QEMU/"sources.lock.json").read_bytes())
        result=verify(data,tracked(),set(lock["sources"]["ring0"]),lambda p:digest(QEMU/p),a.freeze)
        print(json.dumps(result,indent=2))
        return 0
    except (ValueError,KeyError,TypeError,OSError) as e:
        print("ROJO carriles: "+str(e),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
