"""Q35. Una pagina de dibujo, dos mensajes, dos aperturas y cero dispositivos."""
import argparse
import json
import struct
import tempfile
import zlib
from pathlib import Path

from tools.amd.pair_contract import PAGE, ROOT, analyze, assemble, offset, require, sha256
from tools.amd.pair_bench import machine
from tools.amd.resident_guard import compile_fail
from tools.amd.resident_bench import SECOND, observe
from tools.amd.probe_versions import versions
from tools.input.input_bench import boot

REPORT = ROOT/"Reports/desktop-surface.json"
FLAGS = dict(dispatch=True,resident=True,surface=True)
FAULT = {"late_write":(4,0x404000),"read_only":(2,0x404000),
         "nx":(2,0x404000),"guard":(2,0x405000)}


def reference():
    source = (ROOT/"Reports/desktop-0.png").read_bytes()
    require(source[37:41]==b"IDAT","PNG")
    raw = zlib.decompress(source[41:-16])
    require(len(raw)==600*2401 and not any(raw[::2401]),"formato")
    pixels = bytearray()
    digest = 0
    for y in range(8,40):
        for x in range(18,50):
            at = y*2401+1+x*3
            rgb = int.from_bytes(raw[at:at+3],"big")
            pixels += struct.pack("<I",rgb)
            digest = ((digest^rgb)*16777619) & ((1<<64)-1)
    return bytes(pixels),digest


def controls(blob,l):
    cases = dict(normal=(blob,"PR"),repeat=(blob,"PR"),stepping=(blob,"C"))
    def patch(name,at,old,new,status):
        old,new = bytes.fromhex(old),bytes.fromhex(new)
        require(len(old)==len(new) and blob[at:at+len(old)]==old,name)
        cases[name] = blob[:at]+new+blob[at+len(old):],status
    base = 3*PAGE
    patch("clean",base+635,"00020000","00040000","PR")
    patch("late_write",base+738,"4809c20f851c01","89042500404000","PD")
    patch("read_only",base+375,"4809c20f858f02","89042500404000","PD")
    patch("guard",base+375,"4809c20f858f02","8b042500504000","PD")
    patch("nx",base+375,"4809c20f858f02","b800404000ffe0","PD")
    patch("bad_stack",base+16,"55415741564155","31e4e9e9ffffff","PD")
    patch("bad_launch",base+39,"4883fa02","4883fa01","PD")
    patch("duplicate",offset(l["_start.unique"])-8,"8b4704","31c090","N")
    patch("no_guest",offset(l["check_local"])+5,"735b","725b","C")
    patch("no_reference",offset(l["timer_open.enable"])+3,"4c41","4841","X")
    patch("wrong_stamp",offset(l["take_word"])+6,"01","00","PX")
    patch("missing_flush",offset(l["rendezvous.flush"])+5,"b001","b000","PT")
    patch("stale_flush",offset(l["final_ack"])+7,"02","01","PT")
    return cases


def build(folder):
    linked = assemble(folder/"first",**FLAGS)
    require(linked==assemble(folder/"second",**FLAGS),"doble enlace")
    blob,l,h,client = linked
    pin,sites = analyze(*linked,**FLAGS)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["desktop_surface"] and
            (ROOT/pin["sites"]).read_bytes()==sites.encode(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    guards = compile_fail(folder,folder/"first",surface=True)
    require(guards==15,"guardianes NASM incompletos")
    cases = controls(blob,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"control pendiente")
    # Mutaciones independientes del manifiesto. Conservar el cliente
    # coherente con la plantilla para llegar a la validacion de instrucciones.
    changes = [64+5*56+4,64+5*56+40,offset(l["surface_gate.map"])-4,
               offset(l["surface_gate.map"])+19,offset(l["surface_gate.seal"])+13,
               offset(l["surface_wipe"])+44,offset(l["retire.clear"])+14,
               3*PAGE+385,3*PAGE+400,3*PAGE+673,3*PAGE+649]
    for at in changes:
        bad = bytearray(blob)
        bad[at] ^= 2
        try:
            analyze(bytes(bad),l,h,bytes(bad[3*PAGE:3*PAGE+len(client)]),**FLAGS)
        except ValueError:
            continue
        raise ValueError("mutacion permitida "+str(at))
    page,digest = reference()
    head = dict(state="qemu",profile="desktop_surface",sha256=sha256(blob),
                code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                data_bytes=pin["data_bytes"],rust_bytes=len(client),user_mapped_bytes=4*PAGE,
                surface_bytes=PAGE,dimensions=[32,32],xrgb_sha256=sha256(page),digest=digest,
                half_sha256=sha256(page[:2048]+bytes(2048)),static_controls=len(changes),
                writes_to_display=0,cpu_w=None,cpu_c=None,frozen=False)
    return head,l,cases


def check(name,row,blob,status,h):
    require(row["debug"]==status and row["sha256"]==sha256(blob) and
            row["cpu_seconds"]>0 and not row["amdvi_events"],name)
    if status=="PT":
        full = name=="stale_flush"
        acks = [2]+[1]*11 if full else [int(i in (0,2,4)) for i in range(12)]
        require(row["acks"]==acks and row["epoch"]==(SECOND if full else 0) and
                row["retained"]==h["xrgb_sha256" if full else "half_sha256"],name)
        return
    if status not in ("PR","PD"):
        require("workers" not in row,name)
        return
    pair = row["workers"]
    require([w["cpu"] for w in pair]==[2,4] and row["cleared"],name)
    if name in ("bad_stack","bad_launch"):
        require(all(w["trap"]==(2 if name=="bad_stack" else 6) and not w["proof"]
                    for w in pair) and "first" not in row,name)
        return
    a,b = row["first"]
    require([a["cpu"],b["cpu"]]==[2,4] and
            max(a["exit"],b["exit"])<min(w["enter"] for w in pair),name+" orden")
    if name=="clean":
        require(all(w["proof"]==h["digest"] and w["phase"]==3 and not w["trap"]
                    and w["consumed"]==2 for w in (a,b)),name)
    else:
        require(a["trap"]==64 and a["calls"]==4 and not a["proof"] and not a["consumed"]
                and b["phase"]==4 and not b["trap"] and not b["proof"],name+" cancelacion")
    if name in FAULT:
        cpu,address = FAULT[name]
        actor,other = pair if cpu==2 else pair[::-1]
        require(actor["trap"]==14 and actor["cr2"]==address and not other["trap"]
                and other["phase"]==4 and not any(w["proof"] for w in pair),name)
        return
    for w in pair:
        writer = w["cpu"]==4
        require(w["proof"]==h["digest"] and w["consumed"]==2 and w["event"]==16 and
                not w["trap"] and w["phase"]==3 and w["ack"]==1 and
                w["calls"]==(13 if writer else 11) and w["refused"]==(4 if writer else 3)
                and 0<w["exit"]-w["enter"]<50000000,name+" entrega")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="surface-",dir=ROOT/"build/host")).relative_to(ROOT)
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
            if status=="PT":
                row["retained"] = sha256((case/"pending.bin").read_bytes()[28*PAGE:])
            elif status in ("PR","PD"):
                row["cleared"] = (case/"final.bin").read_bytes()[28*PAGE:]==bytes(PAGE)
            r["cases"][name] = row
            print(name,row["debug"],flush=True)
        check(name,r["cases"][name],blob,status,header)
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        target.write_bytes((json.dumps(r,indent=2)+"\n").encode("ascii"))
    print("GREEN QEMU superficie 32x32",len(cases),"casos y 15 rechazos NASM. Sin GOP, USB ni DMA.")


if __name__=="__main__":
    main()
