"""Catalogo de fuentes de sondas METAL. No instala ni integra sus ELF."""
import argparse
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSHOP = ROOT/"LABORATORIO/QEMU"
LOCK = ROOT/"OFICIAL/metal.lock.json"
ARCHIVE = ROOT/"OFICIAL/FUENTES-METAL.zip"

# Una ruta exacta, no todos los ELF presentes en el medio. La sonda 14
# conserva la etiqueta usb_b en su informe, pero se observo segment14.
ADMITTED = (
    ("metal-0e8dd33", "usb14", "EFI/BMO-X2/segment14.elf"),
    ("metal-182a99e", "ryzen_revoke", "EFI/BMO-X2/revoke09.elf"),
    ("metal-377bee4", "ryzen_retire", "EFI/BMO-X2/retire06.elf"),
    ("metal-4e53616", "ryzen_rust", "entry.elf"),
    ("metal-5d0b3ae", "ryzen_survey", "entry.elf"),
    ("metal-65b8eb4", "ryzen_branch", "EFI/BMO-X2/branch07.elf"),
    ("metal-839d0ab", "ryzen_active", "EFI/BMO-X2/active10.elf"),
    ("metal-86baba7", "ryzen_route", "EFI/BMO-X2/route17.elf"),
    ("metal-c47a325", "arena19", "EFI/BMO-X2/arena19.elf"),
    ("metal-dd39524", "ryzen_ap", "entry.elf"),
    ("metal-e007276", "usb_b", "entry.elf"),
    ("metal-e8fa91a", "metal_probe", "entry.elf"),
    ("metal-f80698e", "ryzen_owner", "EFI/BMO-X2/owner08.elf"),
    ("metal-ff64e32", "ryzen_ipi", "entry.elf"),
)
EXCLUDED = {
    "metal-677ffd5": "Arranque visual observado; manifiesto antiguo sin cierre completo de fuentes.",
    "metal-d23af90": "Sonda 04 original rechazada; 04B es la evidencia positiva.",
    "metal18-observation": "Foto original no materializada: falta huella de foto.",
    "active20": "Solo QEMU; sin arranque fisico confirmado.",
    "unified": "Solo QEMU; no hay integracion METAL del CORE con Ring 3.",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_show(rev,path):
    return subprocess.check_output(["git","show",rev+":"+path],cwd=ROOT)


def check_evidence(report,pin,selected,photo_hash):
    if (report.get("state")!="metal" or report.get("outcome")=="rejected"
            or not report.get("scope")):
        raise ValueError("No es una sonda METAL admitida")
    if report.get("photo_sha256") != photo_hash:
        raise ValueError("Foto no coincide")
    if report.get("files_checked_after_boot",{}).get(selected)!=pin.get("sha256"):
        raise ValueError("ELF observado no coincide con el manifiesto")
    if not pin.get("dependencies"):
        raise ValueError("Falta clausura de fuentes")


def collect():
    profiles=[]
    versions={}
    archive_files={}
    for evidence,key,selected in ADMITTED:
        path=WORKSHOP/"Reports"/(evidence+".json")
        raw=path.read_bytes()
        report=json.loads(raw)
        commit=report["commit"]
        if len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError("Revision invalida")
        manifest=json.loads(git_show(commit,"kernel/manifest.json"))
        pin=manifest[key]
        photo=Path(report["photo"])
        if len(photo.parts)!=1:
            raise ValueError("Ruta de foto invalida")
        check_evidence(report,pin,selected,sha((WORKSHOP/"Reports"/photo).read_bytes()))
        sources={}
        for name,expected in sorted(pin["dependencies"].items()):
            p=Path(name)
            if p.is_absolute() or ".." in p.parts or p.parts[0] not in ("kernel","ring3"):
                raise ValueError("Fuente fuera de Ring 0/Ring 3")
            k=(commit,name)
            if k not in versions:
                versions[k]=git_show(commit,name)
            b=versions[k]
            if sha(b)!=expected:
                raise ValueError("Fuente historica distinta: "+name)
            sources[name]=expected
            archive_files[f"{key}-{commit[:7]}/{name}"]=b
        profiles.append(dict(profile=key,commit=commit,evidence=path.relative_to(WORKSHOP).as_posix(),
                             evidence_sha256=sha(raw.replace(b"\r\n",b"\n")),
                             photo=photo.name,photo_sha256=report["photo_sha256"],scope=report["scope"],
                             result=report.get("final","Observacion de placa, solo dentro del alcance"),
                             selected_elf=selected,elf_sha256=pin["sha256"],sources=sources))
    lock=dict(schema=1,state="metal_evidence",integrated=False,installable=False,
              profiles=profiles,excluded=EXCLUDED)
    return lock,archive_files


def export(lock,files):
    # Archivo determinista de solo fuentes historicas por perfil; no ejecutables.
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,"w",compression=zipfile.ZIP_DEFLATED) as z:
        rows={"metal.lock.json":(json.dumps(lock,indent=2,ensure_ascii=True)+"\n").encode("ascii"),**files}
        for name,content in sorted(rows.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,12,28,0,0,0))
            z.writestr(info,content,compress_type=zipfile.ZIP_DEFLATED)
    data=mem.getvalue()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip() is not None or any(sha(z.read(name))!=sha(b) for name,b in files.items()):
            raise ValueError("Archivo de fuentes invalido")
    if ARCHIVE.exists():
        if ARCHIVE.is_symlink() or ARCHIVE.read_bytes()!=data:
            raise ValueError("Exportacion anterior distinta; conservar y revisar")
    else:
        with ARCHIVE.open("xb") as out:
            out.write(data)
    return len(data),sha(data)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init",action="store_true",help="Crear candado inicial; nunca sobrescribir")
    parser.add_argument("--export",action="store_true",help="Exportar fuentes historicas exactas")
    args=parser.parse_args()
    lock,files=collect()
    if args.init:
        with LOCK.open("x",encoding="ascii",newline="\n") as f:
            f.write(json.dumps(lock,indent=2,ensure_ascii=True)+"\n")
    if json.loads(LOCK.read_bytes())!=lock:
        raise ValueError("Candado METAL distinto; revisar")
    unique={(name,h) for p in lock["profiles"] for name,h in p["sources"].items()}
    current=sum((WORKSHOP/name).is_file() and sha((WORKSHOP/name).read_bytes())==h for name,h in unique)
    report=dict(profiles=len(lock["profiles"]),sources_per_profile=sum(len(p["sources"]) for p in lock["profiles"]),
                unique_versions=len(unique),current_identical=current,older_versions=len(unique)-current,
                integrated=False,installable=False)
    if args.export:
        report["archive_bytes"],report["archive_sha256"]=export(lock,files)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
