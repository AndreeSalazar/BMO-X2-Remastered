"""Combined CPU + PCI failures in a single disposable Q35 boot. No metal."""
import argparse
from copy import deepcopy
import json

from tools.input import smt02, usb16, route02
from tools.platform.platform_contract import ROOT, require, sha256

REPORT = ROOT/"Reports/combo02.json"
CASES = {
    "core_1": "bme_0103",
    "prior_pair_5": "bme_0030",
    "odd_only": "port_line",
    "core_0": "xhci_line",
}


def check(key,pci,result,image,reader,pairs):
    usb16.verify(result,image,reader,key,pci)
    before,after = result["before"],result["after"]
    for sample in (before,after):
        rows = sample["route"]["qmp"]
        require(rows==[[ap,0,core,t,ap] for core,pair in enumerate(pairs)
                       for t,ap in enumerate(pair)] and sample["ids"]==[r[4] for r in rows],
                "identidad y SMT")
    require(before["route"]["madt"]==after["route"]["madt"],"MADT alterada")
    ready,done,wanted = smt02.expected(key,pairs)
    events=result["events"]
    acks=sorted(cpu for step,cpu in events if step=="remote_ap.ack")
    require(acks==wanted and after["ready"]==ready and after["done"]==done,
            "acuse combinado")
    require(len(after["route"]["halt"])==11,"falta un AP detenido")
    for ap,row in enumerate(after["route"]["halt"],1):
        require(row[:2]==[ap,ap] and len(row)==4 and row[2] is (ap in wanted)
                and type(row[3]) is bool and (ap not in wanted or row[3]),"retiro CR3")
    require(after["debug"]=="K!" and after["closed"]==1 and after["passes"]==1
            and not any(after["grants"].values()) and not after["tables"]["11"]
            and not after["tables"][str(usb16.LAYOUT.io)]
            and not any(step in ("remote_close.seal","reset_only","finish16","dma_reopen")
                        for step,_ in events),"aborto debe impedir reapertura")
    return dict(ready=ready,done=done,acks=acks,debug=after["debug"],permissions=[])


def negatives(cases,image,reader,pairs):
    rejected=[]
    def deny(name,key,pci,row):
        try:
            check(key,pci,row,image,reader,pairs)
        except ValueError:
            rejected.append(name);return
        raise ValueError("control aceptado "+name)
    for key,pci in CASES.items():
        row=cases[key]
        for other in CASES:
            if key!=other:
                deny("swap_"+key+"_"+other,key,pci,cases[other])
        bad=deepcopy(row);bad["after"]["debug"]="KZ"
        deny("seal_"+key,key,pci,bad)
        bad=deepcopy(row);bad["after"]["passes"]=2
        deny("second_scan_"+key,key,pci,bad)
        bad=deepcopy(row);bad["pci"].pop(2)
        deny("hide_pci_"+key,key,pci,bad)
        bad=deepcopy(row);bad["after"]["grants"]["tx"]=0x10004
        deny("restore_handle_"+key,key,pci,bad)
        bad=deepcopy(row);bad["events"].append(["dma_reopen",0])
        deny("reopen_"+key,key,pci,bad)
    return rejected


def validate(cases,image,l,files,reader):
    host=json.loads((ROOT/"Reports/amd-mp.json").read_bytes())["host"]
    lab=json.loads((ROOT/"Reports/usb16.json").read_bytes())
    pairs=smt02.geometry(host)
    require(set(cases)==set(CASES) and files==lab["files"],"identidad del ELF")
    summary={k:check(k,p,cases[k],image,reader,pairs) for k,p in CASES.items()}
    return dict(target="0.2",profile="usb16",state="qemu",files=files,
                permissions_metal=[],exclusive=False,confirmed_intx_metal=None,
                reader_sha256=reader["sha256"],flush_sha256=smt02.check_flush(image,l),
                faults=CASES,summary=summary,rejected=negatives(cases,image,reader,pairs),
                tools={name:sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n"))
                       for name in ("tools/input/combo02.py","tools/input/usb16.py","tools/input/smt02.py")},cases=cases)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true");mode.add_argument("--record",action="store_true")
    args=p.parse_args()
    folder,image,l,files,reader=smt02.collect()
    if args.review:
        saved=json.loads(REPORT.read_bytes());cases=saved["cases"]
    else:
        cases={}
        for key,pci in CASES.items():
            result=usb16.trial(folder,image,l,files,key,smt02.observe,extra_pci=pci)
            cases[key]=result
    report=validate(cases,image,l,files,reader)
    if args.review:
        require(saved==report,"evidencia distinta")
    else:
        target=REPORT if args.record else folder/"combo02.json"
        target.write_text(usb16.encode(report),"ascii",newline="\n")
    print("Q35 usb16",len(CASES),"fallos dobles;",len(report["rejected"]),"controles; USB B sin entrega en metal.")


if __name__=="__main__":
    main()
