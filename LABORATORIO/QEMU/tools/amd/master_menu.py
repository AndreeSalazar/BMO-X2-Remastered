"""Un medio, dos ELF intactos. Prepara y valida el menu solo en el anfitrion."""
import argparse
import json
import re
import tempfile
import time
from pathlib import Path

from tools.amd.master_compare import (LABEL, LOADER, MENU_CONFIG, MENU_ENTRIES, PAYLOAD,
                                      checked_media, menu_reference, references)
from tools.amd.master_preflight import capture_package, read_package
from tools.amd.master_timing import assemble, inspect, machine
from tools.input.input_bench import boot
from tools.platform.platform_contract import ROOT, require, sha256

MARKER=bytes.fromhex("1a2239")


def package_from_sources(spin,rest,refs):
    _,a=read_package(spin,refs,"spin")
    _,b=read_package(rest,refs,"rest")
    require(a[LOADER]==b[LOADER],"cargadores distintos")
    content={LOADER:a[LOADER],"limine.conf":MENU_CONFIG.read_bytes(),
             MENU_ENTRIES["spin"]:a[PAYLOAD],MENU_ENTRIES["rest"]:b[PAYLOAD]}
    require({p:sha256(body) for p,body in content.items()}==menu_reference(refs),"huellas del menu")
    return content


def write_esp(folder,content):
    folder.mkdir()
    for name,body in content.items():
        p=folder/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(body)


def capture_menu(m,case):
    file="menu.ppm"
    m.command("screendump",filename=file,format="ppm")
    raw=(case/file).read_bytes()
    match=re.match(rb"P6\n(\d+) (\d+)\n255\n",raw)
    if match is None:
        return None
    w,h=map(int,match.groups())
    data=raw[match.end():]
    if w!=800 or h!=600 or len(data)!=w*h*3:
        return None
    # Color exacto de fondo del menu, ausente en OVMF y en los dos ELF.
    if data.count(MARKER*32)<100:
        return None
    return sha256(data)


def select(m,case,mode):
    steps={"spin":0,"rest":1,"retire":2,"branch":3,"owner":4,"revoke":5,"active":6,"segment":7,"route":8,"gsi":9}[mode]
    until=time.monotonic()+20
    digest=None
    while time.monotonic()<until:
        digest=capture_menu(m,case)
        if digest:
            time.sleep(.25)
            if capture_menu(m,case)==digest:
                break
            digest=None
        time.sleep(.2)
    require(digest is not None,"no aparecio el menu")
    m.command("screendump",filename="menu-default.png",format="png")
    # Mas que los 2 s de los medios individuales. El menu no debe
    # abandonar por si solo el selector ni entrar al kernel.
    time.sleep(3.2)
    require(capture_menu(m,case)==digest and not (case/"debug.log").stat().st_size,
            "el menu no espero la eleccion explicita")

    def key(code):
        m.command("send-key",keys=[{"type":"qcode","data":code}],**{"hold-time":60})

    selected=digest
    for _ in range(steps):
        previous=selected
        key("down")
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            candidate=capture_menu(m,case)
            if candidate and candidate!=previous:
                time.sleep(.15)
                if capture_menu(m,case)==candidate:
                    selected=candidate
                    break
            time.sleep(.12)
        require(selected!=previous,"la tecla abajo no cambio la seleccion")
    m.command("screendump",filename="menu-selected.png",format="png")
    # No derivar la identidad del ELF del render del selector:
    # el banco verifica la leyenda y los recibos al terminar el arranque.
    key("ret")
    return dict(default_sha256=digest,selected_sha256=selected,
                waited_without_keys_ms=3200,keys=["down"]*steps+["ret"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spin",required=True,type=Path,help="carpeta esp de PAUSE")
    p.add_argument("--rest",required=True,type=Path,help="carpeta esp de REPOSO")
    args=p.parse_args()
    try:
        refs=references()
        content=package_from_sources(args.spin,args.rest,refs)
        output=Path(tempfile.mkdtemp(prefix="master-menu-",dir=ROOT/"build/host")).resolve()
        esp=output/"esp"
        write_esp(esp,content)
        require(checked_media(esp,refs)==("menu",menu_reference(refs)),"medio combinado invalido")
        print(output.relative_to(ROOT),flush=True)
        rows={}
        for mode in MENU_ENTRIES:
            link,labels=assemble(output/(mode+"-symbols"),mode=="rest")
            require(content[MENU_ENTRIES[mode]]==link,"ELF de depuracion no coincide")
            metrics=inspect(link,labels,mode=="rest")
            case=output/mode
            receipt={}
            def choose(m,c):
                receipt.update(select(m,c,mode))
            run=boot(case,link,lambda m,c,p:capture_package(m,c,labels,mode),
                     local=True,survey="timing",configure_machine=machine,prepared=content,before_boot=choose)
            require(checked_media(case/"esp",refs)==checked_media(esp,refs),"medio cambiado en QEMU")
            rows[mode]=dict(elf_sha256=sha256(link),menu=receipt,screen_sha256=run["screen_sha256"],
                legend=run["legend"],fin=run["fin"],cpus=len(run["owners"]),rounds=metrics["rounds"])
            print("GREEN",LABEL[mode],run["legend"],run["fin"],flush=True)
        require(package_from_sources(args.spin,args.rest,refs)==content,"se alteraron las fuentes")
        result=dict(state="qemu",scope="manual_dual_esp",physical_boot_verified=False,
                    files=menu_reference(refs),variants=rows)
        (output/"report.json").write_text(json.dumps(result,indent=2)+"\n","ascii")
        print("LISTO SOLO EN CARPETA:",esp.relative_to(ROOT))
    except (OSError,ValueError,KeyError,TypeError) as e:
        p.error(str(e))


if __name__=="__main__":
    main()
