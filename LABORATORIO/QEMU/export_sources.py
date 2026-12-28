"""Exportar las fuentes completas del taller sin duplicarlas en Git."""
import io
import json
import subprocess
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
TARGET=ROOT/"LABORATORIO/QEMU/FUENTES-TALLER.zip"

def main():
    rev="00ccd3218a3657b8bc838afdd72ba4a3b5792816"
    blob=subprocess.check_output(["git","archive","--format=zip",rev,"kernel","ring3","REDZ"],cwd=ROOT)
    expected=set(subprocess.check_output(["git","ls-tree","-r","--name-only",rev,"kernel","ring3","REDZ"],cwd=ROOT,text=True).splitlines())
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        files={n for n in z.namelist() if not n.endswith("/")}
        if z.testzip() or expected!=files:
            raise ValueError("Exportacion del taller incompleta")
    if TARGET.exists():
        if TARGET.is_symlink() or TARGET.read_bytes()!=blob:
            raise ValueError("Exportacion anterior distinta; conservar antes de actualizar")
    else:
        with TARGET.open("xb") as out:out.write(blob)
    print(json.dumps(dict(revision=rev,files=len(files),archive_bytes=len(blob),state="laboratory"),indent=2))

if __name__=="__main__":
    main()
