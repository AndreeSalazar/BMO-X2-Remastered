"""Verificador del candidato integrado; nunca instala ni promueve a METAL."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from tools.input.input_contract import dependencies
from tools.services.unified_bench import build
from tools.core.core_lock import check_image

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT/"LABORATORIO/QEMU/sources.lock.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_sources(lock, dependency_map):
    if set(lock) != {"schema","profile","state","installable","image_sha256","sources"}:
        raise ValueError("Formato de manifiesto QEMU")
    if (lock["schema"],lock["profile"],lock["state"],lock["installable"]) != (1,"unified","qemu",False):
        raise ValueError("Alcance QEMU: solo candidato QEMU")
    sources = lock["sources"]
    if set(sources) != {"ring0","ring3"} or any(not isinstance(v,dict) for v in sources.values()):
        raise ValueError("Carriles desconocidos")
    for area,prefix in (("ring0","kernel/"),("ring3","ring3/")):
        if not sources[area] or any(not p.startswith(prefix) or ".." in Path(p).parts for p in sources[area]):
            raise ValueError("Fuente fuera de su carril")
    if (sources["ring0"] | sources["ring3"]) != dependency_map:
        raise ValueError("Dependencias QEMU distintas de los inputs del compilador")


def summary(lock, manifest, report, image):
    check_image("unified",image)
    pin=manifest["unified"]
    if digest(image)!=lock["image_sha256"] or lock["image_sha256"]!=pin["image_sha256"]:
        raise ValueError("Imagen QEMU distinta de CORE")
    return dict(profile="unified",state="qemu",installable=False,metal=False,
                image_sha256=digest(image),image_bytes=len(image),
                ring0_rx_bytes=pin["bytes"],ring0_data_bytes=pin["data_bytes"],
                ring0_sources=len(lock["sources"]["ring0"]),ring3_sources=len(lock["sources"]["ring3"]),
                lock_sha256=digest(LOCK.read_bytes().replace(b"\r\n",b"\n")),
                qemu_boot_executed=False,
                note="Reconstruccion HOST del candidato QEMU; no integra otros perfiles.")


def stage(image, receipt):
    # Un solo ELF, ignorado por Git. Nunca borrar ni sobrescribir una
    # imagen diferente o seguir enlaces hacia una ubicacion externa.
    parent=ROOT/"build"
    if parent.resolve()!=parent or parent.is_symlink():
        raise ValueError("build no es un directorio local")
    target=parent/"candidate-qemu"
    target.mkdir(exist_ok=True)
    if target.resolve()!=target or target.is_symlink():
        raise ValueError("Destino QEMU no local")
    for name, content in (("entry.elf",image),
                          ("receipt.json",(json.dumps(receipt,indent=2)+"\n").encode("ascii"))):
        file=target/name
        if file.is_symlink() or (file.exists() and file.resolve()!=file):
            raise ValueError("Artefacto fuera de QEMU")
        if file.exists():
            if file.read_bytes()!=content:
                raise ValueError("Artefacto diferente; conservar y revisar antes de reemplazar")
        else:
            with file.open("xb") as output:
                output.write(content)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",action="store_true",help="Guardar ELF QEMU verificado en build/candidate-qemu")
    args=parser.parse_args()
    lock=json.loads(LOCK.read_bytes())
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    # El verificador existente coteja dos ensamblados y el contrato binario.
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host",prefix="official-") as tmp:
        folder=Path(tmp)
        report,image,_,_=build(folder,manifest)
        deps=dependencies(folder/"first")
        checked_sources(lock,deps)
        receipt=summary(lock,manifest,report,image)
        if args.stage:
            stage(image,receipt)
    print(json.dumps(receipt,indent=2,ensure_ascii=True))


if __name__=="__main__":
    main()
