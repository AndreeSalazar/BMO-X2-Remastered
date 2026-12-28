"""Jerarquia versionada de BMO. No mueve fuentes ni instala imagenes."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
GESTION = Path(__file__).resolve().parent
PROFILE = GESTION/"perfiles/vista-bmo.json"
SUPER = ROOT.parent/"SUPER GRAFO"
CACHE = ROOT.parent/"SQGrafo/BMO-X2_R/vista-cache"


def binario():
    target = SUPER/"ultra-carpetas/target/release/ultra-carpetas.exe"
    if not target.is_file():
        raise FileNotFoundError("Falta SUPER GRAFO release con carpetas_vista")
    return target


def perfil():
    p=json.loads(PROFILE.read_bytes())
    if set(p)!={"grupos","limite"} or not 1<=len(p["grupos"])<=32:
        raise ValueError("Perfil fuera de alcance")
    prefixes=set()
    for g in p["grupos"]:
        path=g["prefijo"]
        rel=Path(path)
        if (set(g)!={"nombre","prefijo"} or not g["nombre"] or rel.is_absolute()
                or ".." in rel.parts or "\\" in path or path in prefixes
                or not (ROOT/rel).is_dir() or not (ROOT/rel).resolve().is_relative_to(ROOT)):
            raise ValueError("Prefijo no valido: "+path)
        prefixes.add(path)
    return p


def dentro(r,p):
    return r==p or r.startswith(p+"/")


def agrupar(r, grupos):
    matched=[g for g in grupos if dentro(r,g["prefijo"])]
    if matched:
        return max(matched,key=lambda g:len(g["prefijo"]))["nombre"]
    return r.split("/",1)[0] if "/" in r else "(raiz)"


def git_files():
    raw=subprocess.check_output(["git","ls-files","-z"],cwd=ROOT)
    return sorted(set(filter(None,raw.decode("utf8").split("\0"))))


def query(name,args):
    env=dict(os.environ,SUPER_GRAFO_SIN_MEMORIA="1",ULTRA_CACHE_DIR=str(CACHE))
    result=json.loads(subprocess.check_output([binario(),"--consulta",name,ROOT,
                      json.dumps(args,ensure_ascii=True)],cwd=SUPER,env=env,timeout=60))
    if result.get("error"):
        raise ValueError(result["error"])
    return result


def audit():
    p=perfil()
    result=query("carpetas_vista",p)
    if result["modo"]!="virtual" or result["escritura"] is not False or result["recortado"] or result["siguiente"] is not None:
        raise ValueError("Vista incompleta o fuera de alcance")
    names=git_files()
    counts=collections.Counter(agrupar(n,p["grupos"]) for n in names)
    groups={g["nombre"]:g for g in result["grupos"]}
    rows=[]
    for name in sorted(counts.keys()|groups.keys()):
        g=groups.get(name,{})
        rows.append({"grupo":name,"git":counts[name],"indexados":g.get("archivos",0),
                     "bytes_indexados":g.get("bytes",0),"entradas":g.get("entradas",0),
                     "salidas":g.get("salidas",0),"muestra":g.get("rutas",[])[:3]})
    if sum(row["git"] for row in rows)!=len(names):
        raise ValueError("Doble contabilidad")
    return {"estado":"vista_virtual","escritura_proyecto":False,"grupos":rows,
            "git_total":len(names),"indexados":sum(row["indexados"] for row in rows),
            "nota":"Git incluye ocultos; SUPER GRAFO aplica sus exclusiones. Diferencia no es perdida."}


def rules_text(p):
    return "\n".join(g["prefijo"]+" = "+g["nombre"] for g in p["grupos"])


def config_path(root_name):
    base=os.environ.get("XDG_CONFIG_HOME") or os.environ.get("APPDATA")
    if base:
        directory=Path(base)/"ultra/carpetas/gestion"
    else:
        directory=Path.home()/".config/ultra/carpetas/gestion"
    if directory.resolve().is_relative_to(ROOT):
        raise ValueError("Configuracion debe vivir fuera de BMO")
    return directory/(hashlib.sha256(root_name.encode("utf8")).hexdigest()+".json")


def personalize():
    # Use the exact canonical name returned by Rust, including Windows extended path.
    r=query("resumen",{})
    canonical=r["carpeta"]
    if not os.path.samefile(canonical,ROOT):
        raise ValueError("Identidad de proyecto distinta")
    path=config_path(canonical)
    path.parent.mkdir(parents=True,exist_ok=True)
    for parent in (path.parent,path.parent.parent):
        info=parent.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&1024:
            raise ValueError("Configuracion enlazada")
    raw=(json.dumps(rules_text(perfil()),ensure_ascii=True)+"\n").encode("ascii")
    if path.exists():
        if path.is_symlink():
            raise ValueError("Configuracion enlazada")
        if json.loads(path.read_bytes())==json.loads(raw):
            return "Perfil activo sin reescritura"
        raise ValueError("Hay personalizacion distinta; conservarla y revisar antes de reemplazar")
    with path.open("xb") as out:
        out.write(raw)
    if json.loads(path.read_bytes())!=rules_text(perfil()):
        raise ValueError("No se guardo el perfil")
    return "Perfil BMO guardado en SUPER GRAFO"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--personalizar",action="store_true")
    parser.add_argument("--plan",nargs=2,metavar=("ORIGEN","DESTINO"))
    args=parser.parse_args()
    if args.plan:
        # Planning only; even a valid candidate cannot write from BMO.ps1.
        cmd=[sys.executable,"-B",SUPER/"python/organizar/transfer.py","--root",ROOT,
             "--grafo",binario(),"--origin",args.plan[0],"--dest",args.plan[1]]
        return subprocess.call(cmd,cwd=ROOT)
    data=audit()
    if args.personalizar:
        data["personalizacion"]=personalize()
    if args.json:
        print(json.dumps(data,indent=2,ensure_ascii=True))
    else:
        for row in data["grupos"]:
            print(f'{row["grupo"]:<45} {row["git"]:4} Git | {row["indexados"]:4} visible | {row["entradas"]}/{row["salidas"]} cruces')
        print(f'Total Git {data["git_total"]}; indice {data["indexados"]}; no se movieron archivos.')
        if args.personalizar:
            print(data["personalizacion"])
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        print("GESTION: "+str(exc),file=sys.stderr)
        sys.exit(2)
