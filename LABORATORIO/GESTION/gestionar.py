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
import tempfile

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
            "revision":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT).decode().strip(),
            "perfil_sha256":hashlib.sha256(PROFILE.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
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


def regular(path):
    if path.exists() or path.is_symlink():
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info,"st_file_attributes",0)&1024:
            raise ValueError("Configuracion no es archivo regular")


def atomic(path,raw,expected=None):
    regular(path)
    if expected is None:
        with path.open("xb") as out:
            out.write(raw)
        return
    if path.read_bytes()!=expected:
        raise ValueError("Configuracion modificada en paralelo")
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        tmp=Path(out.name)
        out.write(raw)
    try:
        if path.read_bytes()!=expected:
            raise ValueError("Configuracion modificada en paralelo")
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def managed_profile(path, rules):
    """Actualizar solo si coincide con la ultima personalizacion gestionada."""
    marker=path.with_suffix(".managed.json")
    regular(path);regular(marker)
    raw=(json.dumps(rules,ensure_ascii=True)+"\n").encode("ascii")
    mark=(json.dumps({"schema":1,"rules_sha256":hashlib.sha256(rules.encode()).hexdigest()},
                    ensure_ascii=True)+"\n").encode("ascii")
    previous=marker.read_bytes() if marker.exists() else None
    stored=path.read_bytes() if path.exists() else None
    if stored is not None:
        current=json.loads(stored)
        if not isinstance(current,str):
            raise ValueError("Personalizacion invalida")
        if current!=rules:
            old=json.loads(previous) if previous else {}
            if old!={"schema":1,"rules_sha256":hashlib.sha256(current.encode()).hexdigest()}:
                return "Personalizacion del usuario conservada"
            atomic(path,raw,stored)
            result="Perfil gestionado actualizado"
        else:
            result="Perfil activo sin reescritura"
    else:
        atomic(path,raw)
        result="Perfil BMO guardado"
    if previous!=mark:
        atomic(marker,mark,previous)
    return result


def personalize():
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
    return managed_profile(path,rules_text(perfil()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--personalizar",action="store_true")
    parser.add_argument("--plan",nargs=2,metavar=("ORIGEN","DESTINO"))
    parser.add_argument("--ensayar",nargs="+",metavar="ORIGEN=DESTINO")
    args=parser.parse_args()
    if args.ensayar:
        if args.plan or args.personalizar:
            parser.error("--ensayar es un carril separado, sin aplicar")
        cmd=[sys.executable,"-B",SUPER/"python/organizar/ensayar.py","--root",ROOT,
             "--grafo",binario(),"--anchor","LABORATORIO/QEMU","--include-root","LABORATORIO/QEMU/kernel",
             "--verify-module","tools","--verify-arg","dependencies"]
        for pair in args.ensayar:
            cmd.extend(["--move",pair])
        return subprocess.call(cmd,cwd=ROOT)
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
