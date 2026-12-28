"""Sonda 05 en QEMU. Comprobar en RAM los dos bloqueos y el cierre normal."""
import argparse
import json
import struct
import tempfile
from pathlib import Path

from tools.amd.pair_bench import machine
from tools.amd.recovery_checks import FLUSH, LAPIC_TAG, RELOADED, retirement_receipts
from tools.amd.resident_bench import history, SECOND
from tools.amd.rust_probe import check, evidence, inspect, verify
from tools.input.input_bench import boot
from tools.platform.platform_contract import ROOT, H, PAGE, require, sha256

REPORT = ROOT/"Reports/flush-audit.json"
# Generacion, orden de lanzamiento, epoca, acuse por LAPIC.
EXPECTED = {
    "missing_flush": (1,2,0,[1,0,1,0,1]+[0]*7),
    "stale_flush": (2,3,SECOND,[2]+[1]*11),
    "normal": (2,3,SECOND,[2]*12),
}


def snapshot(ram,slots,name):
    require(len(ram)==28*PAGE and slots==PAGE+480,"tamano o tabla de CPU")
    def word(offset):
        return struct.unpack_from("<I",ram,slots+offset)[0]
    receipts = []
    for i in range(12):
        require(word(i*PAGE+LAPIC_TAG)==i,"identidad LAPIC "+str(i))
        receipts.append(word(i*PAGE+RELOADED))
    state = word(FLUSH),word(176),word(228),receipts
    require(state==EXPECTED[name],"generacion, reapertura o acuses "+name)
    if name=="normal":
        retirement_receipts(ram,slots)
    return state


def sample(folder,name,blob,status,labels,files):
    case = (folder/name).resolve()
    def capture(m,c,p):
        row = inspect(m,c,p,blob,labels,history)
        base = m.memory(H+labels["root_pa"])-13*PAGE
        require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-28*PAGE,"raiz fuera de RAM")
        m.command("pmemsave",val=base,size=28*PAGE,filename="audit.bin")
        return row
    row = boot(case,blob,capture,local=True,configure_machine=machine,survey="recovery")
    check(name,evidence(case,files,blob,row,labels),blob,status,True)
    return snapshot((case/"audit.bin").read_bytes(),labels["slots"],name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=host,prefix="flush-") as tmp:
        folder = Path(tmp).relative_to(ROOT)
        head,labels,variants = verify(folder,True)
        report = dict(state="qemu",profile="ryzen_recovery",files=head["files"],cases={})
        for name,state in EXPECTED.items():
            blob,status = variants[name]
            if not args.review:
                state = sample(folder,name,blob,status,labels,head["files"])
                print(name,state,flush=True)
            gen,launch,epoch,acks = state
            report["cases"][name] = dict(sha256=sha256(blob),stage=status,generation=gen,
                                         launch=launch,epoch=epoch,by_lapic=acks)
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    else:
        require(json.loads(REPORT.read_bytes())==report,"informe de generacion distinto")
    print("Revision" if args.review else "QEMU","Sonda 05. Dos bloqueos y un cierre. Sin USB ni DMA.")


if __name__=="__main__":
    main()
