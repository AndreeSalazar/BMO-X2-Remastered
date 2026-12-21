"""Sonda 10. Dos servicios del mismo dominio y retirada ECAM."""
import argparse
import json
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd import branch_bench as branch
from tools.amd.retire_bench import audit_ram
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import EFI, assemble
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256


def offset(pc):
    return pc+PAGE if pc<13*PAGE else pc-10*PAGE


def variants(image,l):
    table = struct.pack("<3Q9I",0,0xe0000000,0xff000000,11,40,1,0x51b36,0x51b36,0,0xd1b36,0x51b36,0xc1b36)
    pos = offset(l["board"])
    lab = image[:pos]+table+image[pos+len(table):]
    def patch(key,delta,a,b,source=lab):
        start = offset(l[key])+delta
        old,new = bytes.fromhex(a),bytes.fromhex(b)
        require(len(old)==len(new) and source[start:start+len(old)]==old,key)
        return source[:start]+new+source[start+len(old):]
    kept = patch("open_local.remove",2,"4887050cb70000","90"*7)
    kept = patch("close_map",0,"48c705c7b5000000000000","90"*11,kept)
    return dict(normal=(lab,"9"),repeat=(lab,"9"),board=(image,"8"),
                no_monitor=(patch("monitor.signal",0,"89042500f00080","90"*7),"8"),
                wrong_group=(patch("monitor",17,"0001","0002"),"8"),
                stale_reply=(patch("task_return",61,"2b","23"),"8"),
                no_identity=(patch("monitor",33,"89142504f00080","90"*7),"8"),
                kept=(kept,"8"),missing=(patch("confirm_fault.accept",14,"f0440fab0501080000","90"*9),"8"),
                stale=(patch("confirm_fault.accept",3,"02","01"),"8"),
                wrong_frame=(patch("confirm_fault",31,"08","09"),"8"),
                wrong_id=(patch("open_local.identify",15,"cc09","c009"),"8"),
                bad_chip=(patch("prepare_map",13,"0009e0fe","0008e0fe"),"8"),
                duplicate_mp=(patch("master_ap.id",0,"8b4604","31c090"),"8"),
                bad_span=(patch("mp_span.found",4,"05","06"),"8"),
                wrong_cpu=(patch("slot.amd",-64,"4439c3","4439c1"),"8"),
                duplicate=(patch("survey.enabled",8,"0fb64603","31c09090"),"5"),
                no_rsdp=(patch("inventory.root",0,"488b052440ffff","31c09090909090"),"2"),
                vendor=(lab,"3"),bad_core=(lab,"7"),
                no_fb=(patch("_start",23,"488b0542100000","31c09090909090"),"F"),
                usb_b_missing=(lab,"8"),usb_b_extra=(lab,"8"),substitute=(lab,"8"),late=(lab,"8"),
                bad_model=(patch("models",14,"0d","0c"),"8"),bad_port=(patch("models",22,"0c","0d"),"8"))


def build(folder):
    from tools.amd.active_contract import analyze
    opts = dict(survey=True,ap=True,ipi=True,retire=True,branch=True,revoke=True,active=True)
    image,l,deps = assemble(folder/"first",**opts)
    require((image,l,deps)==assemble(folder/"second",**opts),"enlace 10 distinto")
    pin,sites = analyze(image,l,deps)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["ryzen_active"] and sites==(ROOT/pin["sites"]).read_bytes(),"contrato 10")
    branch.board_contract(image,l)
    cases = variants(image,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos 10")
    start = offset(l["board"])
    lab = cases["normal"][0]
    require(lab[:start]==image[:start] and lab[start+60:]==image[start+60:],"copia 10")
    targets = [68,124,180,236,2*PAGE+48]+[offset(l[key]) for key in (
        *pin["modules"],"open_local.identify","open_local.remove","open_local.reload","open_local.read",
        "confirm_fault.accept","observe_b.map","observe_b.publish","task_check.both","monitor.signal",
        "monitor.report","monitor.stop","close_map","terminal","board","models","draw.store")]
    for pos in targets:
        bad = bytearray(image)
        bad[pos] ^= 1
        try:
            analyze(bytes(bad),l,deps)
        except ValueError:
            continue
        raise ValueError("mutacion admitida "+str(pos))
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":deps["kernel/boot/ryzen_active.conf"]}
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"cargador")
    return dict(profile="ryzen_active",state="qemu",frozen=False,permissions=[],isolated=False,exclusive=False,
                files=files,mutations=len(targets),code_bytes=pin["bytes"],
                critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"]),l,cases


TASK_FAILURES = {
    "no_monitor":[0,0,0,0,0,96],
    "no_identity":[0,0,0,0,0,96],
    "wrong_group":[0,0,0,0,0,80],
    "stale_reply":[6,0,1,10,0xff9,96],
}


def audit(case,blob,l,status):
    row = json.loads((case/"sample.json").read_bytes())
    trace = branch.cpu_trace((case/"trace").read_text("ascii"))
    require((case/"debug.log").read_text("ascii")==status,"fase")
    row["pci_writes_after_entry"] = 0
    if status=="F":
        return row
    mem = (case/"ram.bin").read_bytes()
    require(len(mem)==15*PAGE and list(struct.unpack_from("<32I",mem,l["results"]))==row["values"],"RAM")
    for base,end in ((0,"code_end"),(13*PAGE,"aux_end"),(14*PAGE,"tasks_end")):
        pos = offset(base)
        require(mem[base:l[end]]==blob[pos:pos+l[end]-base],"RX "+end)
    require(validate_screen(case,blob,l,row["values"])==row["screen_sha256"]==
            sha256((case/"screen.png").read_bytes()),"panel")
    if case.name=="kept":
        pte, = struct.unpack_from("<Q",mem,l["pt"]+64)
        require(pte&~0x20==0x80000000e0103019 and not any(mem[l["pt"]+104:l["pt"]+112]),"hoja retenida")
    else:
        branch.check_closed(mem,l)
    if status=="9":
        row["retirement"] = audit_ram(mem,l,trace)
        row["tasks"] = [1,2]
    return row


def verify(name,row,blob,status):
    if name in TASK_FAILURES:
        require(row["debug"]==status=="8" and row["sha256"]==sha256(blob)
                and row["pci_writes_after_entry"]==0 and row["functions"]==[0,1,3,4],"control "+name)
        v = row["values"]
        require(len(v)==32 and v[0]==8 and v[20:22]==[4095,4095] and v[26:]==branch.revoke_cases()["normal"]
                and v[16:18]+v[22:26]==TASK_FAILURES[name] and len(row["screen_sha256"])==64,name)
        return
    branch.verify(name,row,blob,status,revoke=True)
    if status=="9":
        require(row["values"][16:18]==[6,6] and row["tasks"]==[1,2],"tareas")
    if name=="kept":
        require(row["values"][16:18]==[6,0],"retorno con hoja presente")
    if name in ("board","usb_b_extra","usb_b_missing","substitute","late","bad_model","bad_port"):
        require(row["values"][16:18]==[0,0],"inicio con grupo invalido")


def main():
    from tools.amd.active_contract import REPORT
    from tools.amd.group_reservation import exercise_handoff
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--review-run",type=Path)
    args = parser.parse_args()
    require(not (args.review and args.review_run),"modos")
    folder = Path(tempfile.mkdtemp(prefix="active10-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    head,l,cases = build(folder)
    group = tuple(branch.inventory()["branches"][1]["members"])
    head["handoff"] = exercise_handoff(group)
    path = ROOT/REPORT
    source = args.review_run or folder
    if args.review:
        report = json.loads(path.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases)
                and sha256(path.with_suffix(".png").read_bytes())==
                report["cases"]["normal"]["screen_sha256"],"informe 10")
    else:
        if not args.review_run:
            branch.run_cases(folder,l,cases)
        report = dict(**head,nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                      cases={})
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    rows = report["cases"]
    for name,(blob,status) in cases.items():
        if not args.review:
            files = {p.name:sha256(p.read_bytes()) for p in (source/name/"esp/EFI/BMO-X2").iterdir()}
            require(files==dict(head["files"],**{"entry.elf":sha256(blob)}),"ESP "+name)
            rows[name] = audit(source/name,blob,l,status)
        verify(name,rows[name],blob,status)
    require(rows["normal"]==rows["repeat"],"repeticion")
    if args.review:
        branch.check_menu(rows,active=True)
    else:
        if args.record:
            shutil.copyfile(source/"normal/screen.png",path.with_suffix(".png"))
        else:
            path = folder/"report.json"
        path.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU 10",len(rows),"casos. Dos tareas CPL3. USB B denegado.")


if __name__=="__main__":
    main()
