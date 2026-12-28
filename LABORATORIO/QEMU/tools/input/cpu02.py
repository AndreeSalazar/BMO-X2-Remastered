"""0.2. Retirada ante perdida de identidad o acuse previo en el mismo ELF usb16."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.input import usb15, usb16
from tools.platform.platform_contract import ROOT, LLVM, require, run

REPORT = ROOT/"Reports/cpu02.json"
LOST = [f"lost_{i:02d}" for i in range(12)]
PRIOR = [f"prior_{i:02d}" for i in range(1,12)]
KEYS = [*LOST,"extra_id",*PRIOR,"prior_seal"]


def check(key,result,image,reader):
    usb16.verify(result,image,reader,key)
    after = result["after"]
    # Deducir las identidades desde la traza sin usar la tabla de inyeccion.
    acks = sorted(cpu for step,cpu in result["events"] if step=="remote_ap.ack")
    if key in LOST or key=="extra_id":
        missing = LOST.index(key) if key in LOST else None
        ready = 4095-(1<<missing) if missing is not None else 8191
        expected = [i for i in range(1,12) if i!=missing]
        require(acks==expected and after["ready"]==ready,"AP o identidad incorrecta")
        bits = 1+sum(1<<i for i in acks)
    else:
        bits = 4096 if key=="prior_seal" else 2<<PRIOR.index(key)
        require(not acks and after["ready"]==4095,"ronda sobre estado anterior")
    require(after["done"]==0x80000000+bits and after["passes"]==1
            and result["events"][-1]==["remote_close.abort",0],"cierre indebido")


def review(cases,image,reader):
    require(set(cases)==set(KEYS),"matriz de CPU incompleta")
    rejected = []
    for i,key in enumerate(KEYS):
        check(key,cases[key],image,reader)
        try:
            check(key,cases[KEYS[i-1]],image,reader)
        except ValueError:
            rejected.append(key)
            continue
        raise ValueError("captura ajena aceptada "+key)
    return rejected


def encode(report):
    # Conservar ambas muestras completas y la traza de cada arranque.
    head = json.dumps({k:v for k,v in report.items() if k!="cases"},indent=2)[:-2]
    rows = []
    for key,result in report["cases"].items():
        fields = ",\n".join(f'      "{k}": {json.dumps(v)}' for k,v in result.items())
        rows.append(f'    "{key}": {{\n'+fields+"\n    }")
    data = head+',\n  "cases": {\n'+",\n".join(rows)+"\n  }\n}\n"
    require(json.loads(data)==report and len(data.splitlines())<=1000,"informe incompleto")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="cpu02-",dir=host))
    print(folder,flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image,labels,files,_ = usb15.build(folder,manifest,"usb16",usb16.LAYOUT)
    reader = manifest["usb16"]["clients"]["reader"]
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        cases = saved["cases"]
    else:
        cases = {}
        for key in KEYS:
            cases[key] = usb16.trial(folder,image,labels,files,key)
            check(key,cases[key],image,reader)
    report = dict(target="0.2",profile="usb16",state="qemu",files=files,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  permissions_metal=[],rejected=review(cases,image,reader),cases=cases)
    if args.review:
        require(report==saved,"informe de CPU distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(encode(report),"ascii",newline="\n")
    print("Q35 usb16. 12 perdidas, una identidad extra, 11 acuses previos y un sello previo. Sin permisos.")


if __name__=="__main__":
    main()
