"""Comprobar un recorte de la barra entre servicios aislados de Q35."""
import argparse
import json
import struct
import tempfile
import zlib
from pathlib import Path

from tools.amd.pair_contract import (MASTER, PIXELS, TILE, PAGE, ROOT, analyze,
                                     assemble, offset, require, sha256)
from tools.amd.pair_bench import machine
from tools.amd.resident_bench import observe, interrupted
from tools.amd.probe_versions import versions
from tools.input.input_bench import boot

REPORT = ROOT/"Reports/desktop-tile.json"


def contract(pin,image):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core = manifest["amd_resident"]
    body = pin["modules"]["task_start"]
    pos = offset(body["offset"])
    bound = bytes.fromhex("483d")+struct.pack("<I",pin["clients"]["tile"]["bytes"])
    old = bound[:2]+struct.pack("<I",core["clients"]["master"]["bytes"])
    code = image[pos:pos+body["bytes"]]
    require(code.count(bound)==1,"limite de RIP de usuario")
    equivalent = dict(body,sha256=sha256(code.replace(bound,old)))
    require(dict(pin["modules"],task_start=equivalent)==core["modules"],"nucleo distinto")
    for k in ("bytes","critical_bytes","data_bytes"):
        require(core[k]==pin[k],"diferencia en "+k)
    deps = dict(core["dependencies"])
    del deps[MASTER]
    deps.update({p:pin["dependencies"][p] for p in (TILE,PIXELS)})
    require(deps==pin["dependencies"],"fuentes")
    return dict(base="amd_resident",task_start_sha256=body["sha256"],**{k:pin[k] for k in ("sha256","clients","sites","sites_sha256")},
                sources={p:deps[p] for p in (TILE,PIXELS)})


def reference():
    # Fuente independiente. PNG RGB sin filtro generado por desktop_preview.
    data = (ROOT/"Reports/desktop-0.png").read_bytes()
    require(data[37:41]==b"IDAT","IDAT")
    raw = zlib.decompress(data[41:-16])
    require(len(raw)==600*2401 and not any(raw[::2401]),"formato")
    rgb = b"".join(raw[k:k+3] for j in range(8,40,2) for k in range(j*2401+55,j*2401+151,6))
    result = {}
    for launch in (2,3):
        mask = (1<<64)-1
        total = 0
        for i in range(256):
            color = int.from_bytes(rgb[i*3:i*3+3],"big")
            word = launch<<32 | i<<24 | color
            total = ((total^word)*16777619)&mask
        result[str(launch)] = total
    return sha256(rgb),result


def build(folder):
    args = (True,False,True,True)
    linked = assemble(folder/"a",*args)
    require(linked==assemble(folder/"b",*args),"doble enlace")
    blob,l,h,client = linked
    pin,sites = analyze(*linked,*args)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(contract(pin,blob)==manifest["desktop_tile"] and
            (ROOT/pin["sites"]).read_bytes()==sites.encode(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    # Aun si se actualizan cliente y ELF a la vez, negar salto indirecto,
    # local fuera de pila y cambio del marco de llamada.
    for at,value in [(475,b"\xff\xe0\x90\x90"),(198,b"\x18"),(29,b"\x28")]:
        bad = client[:at]+value+client[at+len(value):]
        start = 3*PAGE
        try:
            analyze(blob[:start]+bad+blob[start+len(client):],l,h,bad,*args)
        except ValueError:
            continue
        raise ValueError("mutacion permitida "+str(at))
    cases = dict(normal=(blob,"PR"),repeat=(blob,"PR"))
    def change(name,pos,before,after,status):
        at = 3*PAGE+pos
        old,new = bytes.fromhex(before),bytes.fromhex(after)
        require(len(old)==len(new) and blob[at:at+len(old)]==old,name)
        cases[name] = blob[:at]+new+blob[at+len(old):],status
    change("clean",241,"80000000","00010000","PR")
    change("early",241,"80000000","00000000","PR")
    change("wrong_pixel",475,"490f45d5","90909090","PD")
    change("bad_stack",16,"55415741564155","31e4e9e9ffffff","PD")
    rgb,proofs = reference()
    require(proofs["2"]!=proofs["3"] and all(proofs.values()),"suma de control ambigua")
    head = dict(state="qemu",profile="desktop_tile",sha256=sha256(blob),
                code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                data_bytes=pin["data_bytes"],rust_bytes=len(client),user_mapped_bytes=3*PAGE,
                crop=[18,8,32,32],step=2,rgb_sha256=rgb,proofs=proofs,
                writes_to_display=0,cpu_w=None,cpu_c=None,frozen=False)
    return head,l,cases


def check(name,row,blob,status,proofs):
    require(row["debug"]==status and row["sha256"]==sha256(blob) and
            row["cpu_seconds"]>0 and not row["amdvi_events"],name)
    a,b = workers = row["workers"]
    require([x["cpu"] for x in workers]==[2,4],name)
    if status=="PD":
        require("first" not in row and not a["proof"] and not b["proof"],name)
        if name=="bad_stack":
            require(all(w["trap"]==2 and not w["consumed"] for w in workers),name)
        else:
            require(a["phase"]==4 and not a["trap"] and b["consumed"]==1,name)
            require(b["trap"]==6,name)
        return
    def complete(pair,epoch):
        require([x["cpu"] for x in pair]==[2,4] and
                max(w["enter"] for w in pair)<min(w["exit"] for w in pair),name)
        for w in pair:
            require(w["proof"]==proofs[str(epoch)] and w["event"]==2048 and
                    w["calls"]==(769 if epoch==2 else 771) and not w["trap"] and
                    w["phase"]==3 and w["consumed"]==256 and
                    0<w["exit"]-w["enter"]<50000000,name+" trama")
    first = row["first"]
    require([w["cpu"] for w in first]==[2,4] and
            max(w["exit"] for w in first)<min(w["enter"] for w in workers),name)
    if name=="clean":
        complete(first,2)
    else:
        count = 0 if name=="early" else 128
        interrupted(*first,count,64)
        require(first[0]["calls"]==3*count+1 and not first[1]["proof"],name)
    complete(workers,3)
    require(all(w["refused"]==2 and w["ack"]==1 for w in workers),name+" retirada")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="tile-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    header,l,cases = build(folder)
    if args.review:
        r = json.loads(REPORT.read_bytes())
        require(all(r[k]==v for k,v in header.items()) and set(r["cases"])==set(cases),"informe")
    else:
        r = dict(**header,**versions(),cases={})
    require(r["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status) in cases.items():
        if not args.review:
            case = (folder/name).resolve()
            def watch(m,c,p):
                return observe(m,c,p,blob,l,status)
            row = boot(case,blob,watch,configure_machine=machine)
            row["amdvi_events"] = (case/"trace").read_text().count("amdvi_")
            r["cases"][name] = row
            print(name,row["debug"],flush=True)
        check(name,r["cases"][name],blob,status,header["proofs"])
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        target.write_bytes((json.dumps(r,indent=2)+"\n").encode("ascii"))
    print("GREEN QEMU recorte 16x16",len(cases),"casos. Sin GOP, USB ni DMA.")


if __name__=="__main__":
    main()
