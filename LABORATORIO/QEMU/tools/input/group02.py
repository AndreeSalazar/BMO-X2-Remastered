"""0.2. Cambiar BME de un miembro por VM durante la sesion de usb16."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.input import usb15, usb16
from tools.platform.platform_contract import ROOT, LLVM, require, run

REPORT = ROOT/"Reports/group02.json"


def check(cases,image,reader):
    require(set(cases)==set(usb16.GROUP) and {v[0] for v in usb16.GROUP.values()}
            =={48,256,257,259,260},"grupo Q35 incompleto")
    for key,(rid,off,value) in usb16.GROUP.items():
        require((off,value)==(4,3),"solo se permite retirar BME en la VM")
        result = cases[key]
        usb16.verify(result,image,reader,key)
        require(result["after"]["branch"][hex(rid)]["command"]==3,"BME sin retirar")
    # Una captura valida para otro hermano no cubre el miembro esperado.
    keys = list(usb16.GROUP)
    for index,key in enumerate(keys):
        other = keys[index-1]
        try:
            usb16.verify(cases[other],image,reader,key)
        except ValueError:
            continue
        raise ValueError("se acepto la captura de otro miembro")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="group02-",dir=host))
    print(folder,flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image,labels,files,_ = usb15.build(folder,manifest,"usb16",usb16.LAYOUT)
    reader = manifest["usb16"]["clients"]["reader"]
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        cases = saved["cases"]
    else:
        cases = {}
        for key in usb16.GROUP:
            cases[key] = usb16.trial(folder,image,labels,files,key)
            usb16.verify(cases[key],image,reader,key)
    check(cases,image,reader)
    report = dict(target="0.2",profile="usb16",state="qemu",files=files,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  members=[usb16.bdf(rid) for rid in usb15.MEMBERS],cross_rejections=len(cases),
                  permissions_metal=[],exclusive=False,cases=cases)
    if args.review:
        require(report==saved,"informe del grupo distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(usb16.encode(report),"ascii",newline="\n")
    print("Q35 usb16, cinco cambios individuales rechazados, cinco intercambios rechazados en HOST")


if __name__=="__main__":
    main()
