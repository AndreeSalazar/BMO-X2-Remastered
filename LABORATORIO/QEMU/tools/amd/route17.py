"""Sonda 17. Doce retiradas y dos muestras de USB B sin escritura PCI."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from tools.amd import branch_bench as branch
from tools.amd.retire_contract import analyze, ROUTE_REPORT, ROUTE_PIN
from tools.metal.metal_contract import EFI, assemble
from tools.platform.platform_contract import ROOT, PAGE, LLVM, require, run, sha256

OPTIONS = dict(survey=True,ap=True,ipi=True,retire=True,branch=True,owner=True,route=True)


def variants(image,l):
    cases = branch.variants(image,l)
    lab = cases["normal"][0]
    def change(label,delta,old,new):
        pos = PAGE+l["observe_b."+label]+delta
        raw,replacement = bytes.fromhex(old),bytes.fromhex(new)
        require(lab[pos:pos+len(raw)]==raw and len(raw)==len(replacement),"parche "+label)
        return lab[:pos]+replacement+lab[pos+len(raw):]
    cases.update(drift=(change("compare",20,"4c3b35","4c3b15"),"8"),
                 bad_pin=(change("command",13,"04","00"),"8"),
                 pending=(change("mask",2,"7407","9090"),"9"),
                 malformed=(change("cap",0,"80f940","80f9ff"),"9"),
                 unreadable=(change("permissions",0,"8b4304","83c8ff"),"9"))
    return cases


def build(folder):
    image,l,deps = assemble(folder/"first",**OPTIONS)
    require(assemble(folder/"second",**OPTIONS)==(image,l,deps),"enlace 17 no reproducible")
    pin,sites = analyze(image,l,deps,branch=True,owner=True,route=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["ryzen_route"] and sites==(ROOT/pin["sites"]).read_bytes(),"contrato 17")
    branch.board_contract(image,l)
    cases = variants(image,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos 17")
    lab = cases["normal"][0]
    at = PAGE+l["board"]
    require(image[:at]==lab[:at] and image[at+60:]==lab[at+60:] and image!=lab,"perfil de placa")
    points = [68,124,180,2*PAGE+48]
    for name in (*pin["modules"],"open_local.remove","open_local.reload","open_local.read",
                 "confirm_fault.accept","observe_b.map","observe_b.command","observe_b.cap",
                 "observe_b.status","observe_b.ext17","observe_b.found17","observe_b.compare",
                 "close_map","terminal","board","models","draw.store"):
        points.append(l[name]+(PAGE if l[name]<14*PAGE else -11*PAGE))
    for pos in points:
        bad = bytearray(image)
        bad[pos] ^= 1
        try:
            analyze(bytes(bad),l,deps,branch=True,owner=True,route=True)
        except ValueError:
            continue
        raise ValueError("mutacion aceptada "+str(pos))
    files = {"entry.elf":ROUTE_PIN,"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":deps["kernel/boot/ryzen_route.conf"]}
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"cargador")
    head = dict(profile="ryzen_route",state="qemu",physical_boot_verified=False,permissions=[],
                isolated=False,exclusive=False,files=files,mutations=len(points),code_bytes=pin["bytes"],
                critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"])
    return head,l,cases


def expected():
    out = {}
    # En este Q35 la rama esta bajo 00:05.0. El puerto y el xHCI anuncian INTA y 10.
    for name,(members,_,_,_,count,reason) in branch.EXPECTED.items():
        usb = 0x10a0000 if members&8 else 0
        port = 0x10a0000 if members&256 else 0
        out[name] = [members,usb|members,members<<16,port|(members&0x13),count,reason]
    out["bad_pin"] = [256,0,0,0,1,0x71]
    out["drift"] = out["changed"]
    out["pending"] = [0x11b,0x10a011b,0x11b0108,0x10a0013,257,0]
    out["malformed"] = [0x11b,0x10a011b,0x11b0000,0x10a011b,257,0]
    out["unreadable"] = [0x11b,0x10a0000,0x11b0000,0x10a011b,257,0]
    return out


def audit(case,blob,l,status):
    row = branch.audit(case,blob,l,status)
    if status!="F":
        require((case/"panel.bin").read_bytes()==blob[3*PAGE:3*PAGE+l["aux_end"]-14*PAGE],"RX auxiliar")
        if case.name in expected() and "retirement" not in row:
            trace = branch.cpu_trace((case/"trace").read_text("ascii"))
            row["retirement"] = branch.audit_ram((case/"ram.bin").read_bytes(),l,trace)
    return row


def review(folder,source=None,record=False):
    head,l,cases = build(folder)
    path = ROOT/ROUTE_REPORT
    if source is None:
        report = json.loads(path.read_bytes())
        rows = report["cases"]
        require(set(rows)==set(cases) and sha256(path.with_suffix(".png").read_bytes())==
                rows["normal"]["screen_sha256"],"casos y captura 17")
    else:
        require(source.resolve().is_relative_to((ROOT/"build/host").resolve()),"origen de muestras")
        if source==folder:
            branch.run_cases(folder,l,cases)
        rows = {}
    for name,(blob,status) in cases.items():
        if source is not None:
            case = source/name
            files = {p.name:sha256(p.read_bytes()) for p in (case/"esp/EFI/BMO-X2").iterdir()}
            require(files==dict(head["files"],**{"entry.elf":sha256(blob)}),"ESP "+name)
            rows[name] = audit(case,blob,l,status)
        branch.verify(name,rows[name],blob,status,route_cases=expected())
    require(rows["normal"]==rows["repeat"],"muestras no reproducibles")
    result = dict(**head,nasm=run("nasm","-v"),
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  cases=rows)
    require(result["nasm"].startswith("NASM version 3.02 "),"NASM")
    if source is None:
        require(report==result,"informe 17 distinto")
    else:
        if record:
            shutil.copyfile(source/"normal/screen.png",path.with_suffix(".png"))
        else:
            path = folder/"report.json"
        data = json.dumps(result,indent=2)+"\n"
        if len(data.splitlines())>1000:
            data = json.dumps(dict(result,cases={}),indent=2).replace('"cases": {}','"cases": {\n'+
                ",\n".join('    '+json.dumps(k)+': '+json.dumps(v) for k,v in rows.items())+'\n  }')+"\n"
        require(json.loads(data)==result and len(data.splitlines())<=1000,"informe 17")
        path.write_text(data,"ascii",newline="\n")
    print("GREEN Q35 17",len(rows),"casos. Doce CPU y dos inventarios. Sin entrega de B.")
    return cases["board"][0],l,rows["board"]


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--review-run",type=Path)
    args = parser.parse_args()
    require(not (args.review_run and args.review),"modos incompatibles")
    folder = Path(tempfile.mkdtemp(prefix="route17-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    review(folder,None if args.review else args.review_run or folder,args.record)
