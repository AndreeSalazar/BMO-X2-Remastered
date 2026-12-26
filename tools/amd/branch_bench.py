"""Sondas 07 a 09. Comparar el ELF de placa y las copias de control Q35."""
import argparse
import json
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd.group_reservation import review_group
from tools.amd.retire_bench import audit_ram, capture, machine
from tools.amd.retire_contract import BRANCH_REPORT, REVOKE_REPORT, OWNER_REPORT, analyze
from tools.amd.retire_media import BRANCH_ELF, REVOKE_ELF, OWNER_ELF, expected
from tools.amd.ryzen_inventory import review as inventory
from tools.metal.metal_bench import validate_screen
from tools.input.input_bench import boot
from tools.input.input_inventory import configure
from tools.metal.metal_contract import EFI, assemble
from tools.metal.usb_b_controls import group
from tools.platform.pci_review import ranges
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256


def variants(image,l,owner=False,revoke=False):
    # Solo la copia de control recibe los datos de Q35. Codigo intacto.
    addr = PAGE+l["board"]
    table = struct.pack("<3Q9I",0,0xe0000000,0xff000000,11,40,1,0x51b36,0x51b36,0,
                        0xd1b36,0x51b36,0xc1b36)
    lab = image[:addr]+table+image[addr+len(table):]
    def patch(label,offset,before,after):
        pos = PAGE+l[label]+offset
        raw = bytes.fromhex(before)
        new = bytes.fromhex(after)
        require(lab[pos:pos+len(raw)]==raw and len(new)==len(raw),label)
        return lab[:pos]+new+lab[pos+len(new):]
    cases = dict(normal=(lab,"9"),board=(image,"8"),usb_b_missing=(lab,"8"),usb_b_extra=(lab,"8"),
                substitute=(lab,"8"),late=(lab,"8"),
                bad_model=(patch("models",14,"0d","0c"),"8"),
                bad_port=(patch("models",22,"0c","0d"),"8"),
                changed=None if revoke else (patch("observe_b.compare",7,"4c3b1d","4c3b15"),"8"),
                kept=(patch("open_local.remove",2,"4887053eb50000" if revoke else "48870567b50000","90"*7),"8"),
                stale=(patch("confirm_fault.accept",3,"02","01"),"8"),
                missing=(patch("confirm_fault.accept",14,"f0440fab053e060000" if revoke else "f0440fab056b060000","90"*9),"8"),
                wrong_frame=(patch("confirm_fault",31,"08","09"),"8"),
                bad_chip=(patch("prepare_map",13,"0009e0fe","0008e0fe"),"8"),
                duplicate_mp=(patch("master_ap.id",0,"8b4604","31c090"),"8"),
                bad_span=(patch("mp_span.found",4,"05","06"),"8"),
                wrong_cpu=(patch("slot.amd",-64,"4439c3","4439c1"),"8"),
                duplicate=(patch("survey.enabled",8,"0fb64603","31c09090"),"5"),
                no_rsdp=(patch("inventory.root",0,"488b05690f0000","31c09090909090"),"2"),
                vendor=(lab,"3"),bad_core=(lab,"7"),no_fb=(patch("_start",23,"488b0542100000","31c09090909090"),"F"),
                repeat=(lab,"9"))
    if owner:
        cases.update(pending=(patch("observe_b.mask",2,"7410","9090"),"9"),
                     unreadable=(patch("observe_b.command",7,"8b4304","83c8ff"),"9"),
                     malformed=(patch("observe_b.cap",0,"80f940","80f9ff"),"9"),
                     drift=(patch("observe_b.compare",20,"4c3b35","4c3b15"),"8"))
    if revoke:
        del cases["changed"]
        # Conservar la hoja incluso al cerrar por error. De otro modo el
        # cierre del BSP podria generar fallos tardios en los otros hilos.
        kept = bytearray(cases["kept"][0])
        pos = PAGE+l["close_map"]
        require(kept[pos:pos+11].hex()=="48c7050db4000000000000","cierre 09")
        kept[pos:pos+11] = b"\x90"*11
        cases["kept"] = (bytes(kept),"8")
        cases["wrong_id"] = (patch("open_local.identify",15,"ee07","e207"),"8")
    return cases


def config(args,key,bridge,l):
    cpu = machine(args.copy(),"no_smt" if key=="bad_core" else key,False)
    devices = configure(args,key if key.startswith("usb_b") else "usb_b",True)
    devices = devices[devices.index("amd-iommu,dma-remap=on")+1:]
    if key in ("substitute","late"):
        i = next(i for i,x in enumerate(devices) if "id=fn4" in x)
        if key=="substitute":
            devices[i] = devices[i].replace("00.4","00.2")
        else:
            devices += ["-device","pci-testdev,bus=port1,addr=01.0,id=late"]
    start = H+l["open_local.reload"]
    extra = ""
    if "monitor" in l:
        extra = "".join(f",{H+l[key]:#x}+1" for key in ("monitor","monitor.report","task_return","open_local.remove"))
    return cpu+devices+["-trace","enable=pci_cfg_write","-d","exec,nochain",
                        "-dfilter",f"{H:#x}+1,{start:#x}+0x19{extra}"]


def run_cases(folder,l,cases,owner=False,revoke=False):
    for name,(blob,status) in cases.items():
        case = folder/name
        def sample(m,c,p):
            row = capture(m,c,p,blob,l,status,branch=True)
            if name!="late":
                row["functions"] = group(m)
            return row
        row = boot(case,blob,sample,local=True,survey="active" if "monitor" in l else "route17" if "observe_b.ext17" in l else "revoke" if revoke else "owner" if owner else "branch",
                   configure_machine=lambda a,k,b:config(a,k,b,l))
        (case/"sample.json").write_text(json.dumps(row),"ascii")
        print(name,status,row.get("values",[])[20:],flush=True)


# Miembros presentes, BME heredado, ACS incompleto, ACS del puerto, consultas y motivo.
FULL = [0x11b]*3+[95,257,0]
CLOSED = [0]*5+[0x70]
EXPECTED = {
    "normal":FULL,"repeat":FULL,"board":CLOSED,
    "usb_b_missing":[0x10b]*3+[95,257,0x72],
    "usb_b_extra":[0x11b]*3+[95,7,0x72],
    "substitute":[0x103]*3+[95,4,0x72],
    "late":[0x11b]*3+[95,10,0x72],
    "bad_model":[0x103]*3+[95,5,0x72],
    "bad_port":[0]*4+[1,0x71],
    "changed":FULL[:-1]+[0x73],
}
ACK = [4095,4095,1,12,4095,0]


def check_routes(group,scopes,sources):
    # Exigir cobertura directa de cada RID. Rechazar alias en ambos sentidos.
    for rid in group:
        matches = [r["alias"] for r in scopes if r["first"]<=rid<=r["last"]]
        require(matches==[None] and all(r["alias"]!=rid for r in scopes),"alias o cobertura IVHD")
    require(all(r["source"] not in group for r in sources),"fuente especial en el grupo")


def board_contract(image,l):
    host = inventory()
    branch = host["branches"][1]
    require(branch["members"]==[65,11008,11009,11011,11012] and not branch["private"]
            and not branch["acs_verified"] and not host["permissions"],"inventario USB B")
    scopes = ranges(bytes.fromhex(host["firmware"]["scopes"]))
    check_routes(branch["members"],scopes,host["routes"])
    models = {}
    for row in host["rows"]:
        slot,fn = divmod(row["address"],65536)
        vendor,device = (int(x,16) for x in row["model"].split(":"))
        models[256*row["bus"]+8*slot+fn] = device<<16|vendor
    require(struct.unpack_from("<3Q9I",image,PAGE+l["board"])==(
        0,0xf0000000,0x7f000000,0x8000001e,65,43,models[11008],models[11009],
        0,models[11011],models[11012],models[65]),"modelos del Ryzen")


def check_menu(rows,owner=False,revoke=False,active=False):
    from tools.amd.retire_media import ACTIVE_ELF
    revoke = revoke or active
    key = "active" if active else "revoke" if revoke else "owner" if owner else "branch"
    elf = ACTIVE_ELF if active else REVOKE_ELF if revoke else OWNER_ELF if owner else BRANCH_ELF
    modes = ["spin","rest","retire","branch"]+(["owner","revoke"] if revoke else ["owner"] if owner else [])
    if active:
        modes.append("active")
    menu = json.loads((ROOT/f"Reports/ryzen-{key}-menu.json").read_bytes())
    require(menu["state"]=="qemu" and not menu["physical_boot_verified"]
            and menu["files"]==expected(True,owner or revoke,revoke,active) and menu["files"][elf]==rows["board"]["sha256"]
            and menu["files"][elf]!=rows["normal"]["sha256"],"medio o variante de laboratorio")
    choices = menu["variants"]
    require(set(choices)==set(modes) and
            len({v["menu"]["default_sha256"] for v in choices.values()})==1 and
            len({v["menu"]["selected_sha256"] for v in choices.values()})==len(modes) and
            choices[key]["screen_sha256"]==rows["board"]["screen_sha256"],"menu de grupo")
    for steps,key in enumerate(modes):
        data = choices[key]["menu"]
        require(data["keys"]==["down"]*steps+["ret"] and data["waited_without_keys_ms"]>=3200,
                "seleccion "+key)


def build(folder,owner=False,revoke=False):
    profile = "ryzen_revoke" if revoke else "ryzen_owner" if owner else "ryzen_branch"
    opts = dict(survey=True,ap=True,ipi=True,retire=True,branch=True,owner=owner,revoke=revoke)
    image,l,deps = assemble(folder/"first",**opts)
    require((image,l,deps)==assemble(folder/"second",**opts),"reproducibilidad de grupo")
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin,sites = analyze(image,l,deps,branch=True,owner=owner,revoke=revoke)
    require(pin==manifest[profile] and sites==(ROOT/pin["sites"]).read_bytes(),"contrato de grupo")
    board_contract(image,l)
    cases = variants(image,l,owner,revoke)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos de grupo")
    for key in ("normal","board"):
        require(cases[key][0][PAGE:PAGE+pin["bytes"]]==image[PAGE:PAGE+pin["bytes"]],"codigo")
    specific = (("open_local.identify","observe_b.save","observe_b.publish") if revoke else
                ("observe_b.cap","observe_b.compare","observe_b.mask"))
    changes = [68,124,2*PAGE+48]+[PAGE+l[key] for key in (
        *pin["modules"],"open_local.remove","open_local.reload","open_local.read",
        "confirm_fault.accept","observe_b.map",*specific,
        "observe_b.command","close_map","terminal","board","models","draw.store")]
    for offset in changes:
        bad = bytearray(image)
        bad[offset] ^= 1
        try:
            analyze(bytes(bad),l,deps,branch=True,owner=owner,revoke=revoke)
        except ValueError:
            continue
        raise ValueError("aceptado "+str(offset))
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":deps["kernel/boot/"+profile+".conf"]}
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"cargador")
    return dict(profile=profile,state="qemu",frozen=False,permissions=[],isolated=False,
                files=files,mutations=len(changes),code_bytes=pin["bytes"],
                critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"]),l,cases


def cpu_trace(trace):
    marker = f"/{H:x}/"
    require(trace.count(marker)==1 and "pci_cfg_write" in trace.split(marker)[0],"inicio de traza")
    body = trace.split(marker)[1].partition("\n")[2]
    require("pci_cfg_write" not in body and "amdvi_" not in body,"escritura tras entrada")
    require("Trace 0:" in trace.split(marker)[0].splitlines()[-1],"entrada no registrada")
    return body


def owner_cases():
    # OVMF deja el decodificador y BME activos. Los tres pci-testdev carecen de PCIe.
    out = {}
    for name,(mask,_,_,_,count,reason) in EXPECTED.items():
        out[name] = [mask,mask*0x10001,mask<<16,mask&0x13,count,reason]
    out["pending"] = [0x11b,0x11b011b,0x11b0108,0x13,257,0]
    out["unreadable"] = [0x11b,0,0,0x11b,257,0]
    out["malformed"] = [0x11b,0x11b011b,0x11b0000,0x11b,257,0]
    out["drift"] = out["changed"]
    return out


REVOKE_CPU = ("wrong_cpu","wrong_id","wrong_frame","kept","stale","missing")
REJECTED = [4095,0,0,0,0,48]


def check_closed(mem,l):
    for index in (8,13):
        require(struct.unpack_from("<Q",mem,l["pt"]+8*index)==(0,),"ventana ECAM abierta")


def revoke_cases():
    out = {}
    for name,(mask,masters,_,_,count,reason) in EXPECTED.items():
        if name!="changed":
            identity = [0x103,0xd1b36] if mask&8 else [0,0]
            out[name] = [mask,masters,*identity,count,reason]
    for name in REVOKE_CPU:
        out[name] = out["normal"]
    return out


def audit(case,blob,l,status,owner=False,revoke=False):
    row = json.loads((case/"sample.json").read_bytes())
    trace = cpu_trace((case/"trace").read_text("ascii"))
    require((case/"debug.log").read_text("ascii")==status,"fase")
    row["pci_writes_after_entry"] = 0
    if status=="F":
        return row
    mem = (case/"ram.bin").read_bytes()
    require(len(mem)==13*PAGE and mem[:l["code_end"]]==blob[PAGE:PAGE+l["code_end"]]
            and list(struct.unpack_from("<32I",mem,l["results"]))==row["values"],"volcado")
    require(validate_screen(case,blob,l,row["values"])==row["screen_sha256"]
            ==sha256((case/"screen.png").read_bytes()),"pantalla")
    require(not any(mem[l["pt"]+104:l["pt"]+112]),"ventana abierta")
    if revoke and case.name=="kept":
        pte, = struct.unpack_from("<Q",mem,l["pt"]+64)
        require(pte&~0x20==0x80000000e0103019,"control con ECAM presente")
    elif revoke and (case.name in EXPECTED or case.name in REVOKE_CPU):
        check_closed(mem,l)
    if status=="9" or (not revoke and case.name in (owner_cases() if owner else EXPECTED)):
        row["retirement"] = audit_ram(mem,l,trace)
    return row


def verify(name,row,blob,status,owner=False,revoke=False,route_cases=None):
    tests = route_cases if route_cases is not None else revoke_cases() if revoke else owner_cases() if owner else EXPECTED
    require(row["debug"]==status and row["sha256"]==sha256(blob)
            and row["pci_writes_after_entry"]==0,"identidad "+name)
    functions = {"usb_b_missing":[0,1,3],"usb_b_extra":[0,1,3,4,5],"substitute":[0,1,2,3]}
    if name!="late":
        require(row["functions"]==functions.get(name,[0,1,3,4]),"funciones "+name)
    if status=="F":
        return
    v = row["values"]
    require(len(v)==32 and v[0]==int(status) and len(row["screen_sha256"])==64,"fase "+name)
    require(v[26:]==tests.get(name,CLOSED),"grupo "+name+str(v[26:]))
    if revoke and name in tests and status!="9":
        if name=="wrong_cpu":
            require(v[20:26]==[4095,1,0,0,0,96],"solo BSP listo")
        elif name not in REVOKE_CPU or name=="wrong_id":
            require(v[20:26]==(REJECTED if name!="wrong_id" else REJECTED[:-1]+[80]),"rechazo "+name)
    elif name in tests:
        require(v[1:4]==[11,0xa20f12,0] and v[10:13]==[12,0,4095] and v[20:26]==ACK
                and row["retirement"]==dict(reloaded=list(range(12)),faults=12,
                                             loan_present=False,reused=False),"retirada "+name)
    if name in ("kept","wrong_frame","missing","stale"):
        require(v[20:23]==ACK[:3] and v[23:26]=={
            "missing":[12,0,96],"stale":[12,4095,80]}.get(name,[0,0,80]),"acuse "+name)
    if name in ("duplicate_mp","bad_span"):
        require(v[20:26]==[0]*6,"MP incompleto "+name)
    if name in ("wrong_cpu","bad_chip"):
        require(v[22:25]==[0,0,0] and v[25]==(96 if name=="wrong_cpu" else 32),name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    parser.add_argument("--review-run",type=Path)
    parser.add_argument("--owner",action="store_true",help="Verificar sonda 08")
    parser.add_argument("--revoke",action="store_true",help="Verificar sonda 09")
    args = parser.parse_args()
    revoke = args.revoke
    require(not (revoke and args.owner),"elegir una sonda")
    owner = args.owner
    require(not (args.review_run and args.review),"modos incompatibles")
    folder = Path(tempfile.mkdtemp(prefix="revoke09-" if revoke else "owner08-" if owner else "branch07-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    head,l,cases = build(folder,owner,revoke)
    source = args.review_run or folder
    path = ROOT/(REVOKE_REPORT if revoke else OWNER_REPORT if owner else BRANCH_REPORT)
    if args.review:
        report = json.loads(path.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases)
                and sha256(path.with_suffix(".png").read_bytes())==
                report["cases"]["normal"]["screen_sha256"],"informe de grupo")
    else:
        if not args.review_run:
            run_cases(folder,l,cases,owner,revoke)
        report = dict(**head,nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                      cases={})
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    rows = report["cases"]
    for name,(blob,status) in cases.items():
        if not args.review:
            files = {p.name:sha256(p.read_bytes()) for p in (source/name/"esp/EFI/BMO-X2").iterdir()}
            require(files==dict(head["files"],**{"entry.elf":sha256(blob)}),"ESP "+name)
            rows[name] = audit(source/name,blob,l,status,owner,revoke)
        verify(name,rows[name],blob,status,owner,revoke)
    require(rows["normal"]==rows["repeat"],"repeticion")
    if owner:
        reservation = review_group(folder,rows)
        if args.review:
            require(report["reservation"]==reservation,"reserva de grupo")
        else:
            report["reservation"] = reservation
    if args.review:
        check_menu(rows,owner,revoke)
    if not args.review:
        if args.record:
            shutil.copyfile(source/"normal/screen.png",path.with_suffix(".png"))
        else:
            path = folder/"report.json"
        path.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU 09" if revoke else "GREEN QEMU 08" if owner else "GREEN QEMU 07",len(rows),"casos. Grupo denegado. Aislamiento pendiente.")


if __name__=="__main__":
    main()
