"""Dos concesiones de servicio, solo en Q35 TCG. Cero dispositivos."""
import argparse
import json
import struct
import tempfile
import time
from pathlib import Path

from tools.amd.pair_bench import machine, ordered, pages, snapshot
from tools.amd.pair_contract import ROOT, PAGE, H, analyze, assemble, offset
from tools.amd.probe_versions import versions
from tools.amd.resident_guard import compile_fail
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.platform.platform_contract import require, sha256

REPORT = ROOT/"Reports/amd-resident.json"
SECOND = 0x40000


def controls(image,l):
    cases = dict(normal=(image,"PR"),repeat=(image,"PR"),stepping=(image,"C"))
    def patch(name,start,before,after,status):
        end = start+len(before)//2
        require(len(before)==len(after) and image[start:end].hex()==before,name)
        cases[name] = image[:start]+bytes.fromhex(after)+image[end:],status
    def change(name,key,d,before,after,status):
        patch(name,offset(l[key])+d,before,after,status)
    base = 3*PAGE
    patch("clean",base+256,"4881fb00200200","4881fb01200200","PR")
    patch("page_recovery",base+645,"6a045e6a01594c89","488b042500104000","PR")
    patch("bad_cancel",base+654,"31d2","b201","PD")
    patch("cancel_late",base+256,"4881fb00200200","4881fb00200300","PD")
    patch("cancel_early",base+256,"4881fb00200200","4881fb00000200","PR")
    cases["cancel_wait"] = ordered(cases["cancel_early"][0],l,2,68),"PR"
    patch("bad_launch",base+33,"4883fa02","4883fa01","PD")
    change("lost_ipi","notify_peer.send",0,"41c7830003000032000000","90"*11,"PR")
    quota = image.index(bytes.fromhex("4181b99800000020030000"))+7
    patch("quota",quota,"20030000","20000000","PD")
    change("duplicate","_start.unique",-8,"8b4704","31c090","N")
    change("no_guest","check_local",5,"735b","725b","C")
    change("missing","release.send",8,"0c","0b","T")
    change("no_reference","timer_open.enable",3,"4c41","4841","X")
    change("missing_flush","rendezvous.flush",5,"b001","b000","PT")
    change("stale_flush","final_ack",7,"02","01","PT")
    change("stale_epoch","release_second",6,"00000400","00000000","PX")
    change("wrong_stamp","take_word",6,"01","00","PX")
    site = l["reopen.ready"]
    change("boundary","reopen.ready",1,struct.pack("<i",l["remap_pair"]-site-5).hex(),
           struct.pack("<i",l["timeout"]-site-5).hex(),"PT")
    for name,code in dict(io="e680",foreign_page="488b042500100080",stack_nx="b800204000ffe0",
                          bad_stack="31e4e9e9ffffff").items():
        patch(name,base+16,"5541574156415541"[:len(code)],code,"PD")
    return cases


def history(raw,l):
    result = []
    for j,cpu in enumerate((2,4)):
        def field(off,fmt="I"):
            return struct.unpack_from("<"+fmt,raw,l["slots"]+3248+j*128+off-64)[0]
        require(field(156)==1 and not field(96,"Q") and not field(104,"Q"),"historia")
        result.append(dict(cpu=cpu,event=field(64),halts=field(68),consumed=field(112),
                           phase=field(120),proof=field(128,"Q"),trap=field(140),
                           calls=field(152),enter=field(160,"Q"),exit=field(168,"Q")))
    return result


def observe(m,c,p,elf,l,status):
    until = time.monotonic()+12
    while (c/"debug.log").read_text()=="P" and time.monotonic()<until:
        time.sleep(.01)
    m.command("stop")
    debug = (c/"debug.log").read_text()
    require(debug==status or (c.name=="lost_ipi" and debug=="PD"),c.name+" "+repr(debug))
    row = dict(debug=debug,sha256=sha256(elf),cpu_seconds=process_seconds(p))
    if debug in ("PR","PD"):
        epoch = SECOND if debug=="PR" or c.name in ("cancel_late","lost_ipi") or (
            "surface_page" in l and c.name in ("late_write","read_only","guard","nx")) else 0
        row["workers"] = snapshot(m,c,l,elf,False,epoch)
        if epoch:
            row["first"] = history((c/"final.bin").read_bytes(),l)
    elif status=="PT":
        base = m.memory(H+l["root_pa"])-13*PAGE
        surface = "surface_page" in l
        m.command("pmemsave",val=base,size=(28+surface)*PAGE,filename="pending.bin")
        raw = (c/"pending.bin").read_bytes()
        pages(raw,base,False,surface)
        row["acks"] = [raw[l["slots"]+i*PAGE+156] for i in range(12)]
        row["epoch"] = struct.unpack_from("<I",raw,l["slots"]+228)[0]
        row["empty"] = not any(raw[25*PAGE:27*PAGE])
        if c.name=="boundary":
            row["first"] = history(raw,l)
            for i in (2,4):
                s = l["slots"]+i*PAGE
                require(not any(raw[s+64:s+84]+raw[s+92:s+156]+raw[s+184:s+192]+
                                raw[s+216:s+224]+raw[s+232:s+256]+raw[s+480:s+512]+
                                raw[s+1536:s+2048]),"residuos de servicio")
    return row


def complete(pair,launch):
    first = launch*65536
    total = sum(range(first,first+255*256))
    require([w["cpu"] for w in pair]==[2,4] and
            max(w["enter"] for w in pair)<min(w["exit"] for w in pair),"solape")
    for w in pair:
        leader = w["cpu"]==(2 if launch==2 else 4)
        require(w["proof"]==total+(leader<<32) and not w["trap"] and w["event"]==2048 and
                w["consumed"]==256 and w["phase"]==3 and w["calls"]==(769 if launch==2 else 771)
                and 0<w["exit"]-w["enter"]<50000000,"resultado del servicio")


def interrupted(actor,other,count,trap):
    require(actor["trap"]==trap and actor["consumed"]==count and not actor["proof"] and
            actor["phase"]==0 and actor["event"]&7==0 and
            other["phase"]==4 and not other["trap"] and other["event"]==count*8+2 and
            max(0,count-1)<=other["consumed"]<=count,"cancelacion sin retiro")


def check(name,row,blob,status):
    debug = row["debug"]
    require((debug==status or (name=="lost_ipi" and debug=="PD")) and
            row["sha256"]==sha256(blob) and row["cpu_seconds"]>0 and not row["amdvi_events"],name)
    if debug=="PT":
        epoch = SECOND if name=="stale_flush" else 0
        require(row["epoch"]==epoch and row["empty"]==(name=="boundary"),name+" reserva")
        if name=="boundary":
            require(row["acks"]==[1]*12,name)
            interrupted(*row["first"],32,64)
        else:
            expected = [2]+[1]*11 if epoch else [int(i in (0,2,4)) for i in range(12)]
            require(row["acks"]==expected,name+" barrera")
        return
    if debug not in ("PR","PD"):
        require("workers" not in row and "first" not in row,name)
        return
    a,b = pair = row["workers"]
    require([a["cpu"],b["cpu"]]==[2,4] and
            all(w["ack"]==(0xfffffffe if w["trap"] else 1) for w in pair),name+" acuse")
    if debug=="PR" or name in ("cancel_late","lost_ipi"):
        first = row["first"]
        require([x["cpu"] for x in first]==[2,4] and
                max(x["exit"] for x in first)<min(x["enter"] for x in pair),name+" epocas")
        if name in ("clean","cancel_late"):
            complete(first,2)
        else:
            count = 0 if name in ("cancel_early","cancel_wait") else 32
            interrupted(*first,count,14 if name=="page_recovery" else 64)
            require(first[0]["calls"]==count*3+(name!="page_recovery"),name+" cuota")
            if name=="cancel_wait":
                require(first[1]["halts"]>0,name)
    else:
        require("first" not in row,name+" reapertura prohibida")
    if name=="lost_ipi":
        require(not a["ipi"] and not b["ipi"],name)
    if debug=="PR":
        complete(pair,3)
        require(all(w["refused"]==2 for w in pair),name+" handles caducados")
    elif name=="cancel_late":
        interrupted(b,a,32,64)
    elif name=="bad_cancel":
        interrupted(a,b,32,6)
        require(a["refused"]==1,"argumento de CANCEL")
    elif name in ("quota","lost_ipi"):
        require(any(w["trap"]==1 and (w["calls"]==33 if name=="quota"
                    else w["exit"]-w["enter"]>=50000000) for w in pair),name)
    else:
        code = dict(bad_launch=6,io=13,foreign_page=14,stack_nx=14,bad_stack=2)[name]
        require(all(w["trap"]==code and not w["consumed"] and not w["proof"] for w in pair),name)


def verify(folder):
    built = assemble(folder/"first",True,False,True)
    require(built==assemble(folder/"second",True,False,True),"doble enlace")
    elf,l,h,client = built
    pin,sites = analyze(*built,True,False,True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(manifest["amd_resident"]==pin and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    cases = controls(elf,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"falta control")
    changes = [68,124,180,236,292,160,272,2*PAGE+72,3*PAGE+3,3*PAGE+16,3*PAGE+645]
    changes += [offset(l[k]) for k in (*pin["modules"],"start_service","gate_b","retire",
                "cancel_self","wait_check","wait_woke","take_word.stamp","check_retired",
                "check_retired.failed","check_retired.done","joined.save","final_ack",
                "remap_pair","release_second","flush_all","reopen.worker","flush_all.wipe")]
    # Cambios aun con instrucciones validas deben romper la politica de escritura.
    for target,d in (("48894340",2),("488d7b70b90b000000",5),("b900040000f348ab",1),("4889d74881c300200000",7)):
        raw = bytes.fromhex(target)
        pos = elf.index(raw,offset(l["flush_all.wipe"]))+d
        bad = bytearray(elf)
        bad[pos] ^= 1
        try:
            analyze(bytes(bad),l,h,client,True,False,True)
        except ValueError:
            continue
        raise ValueError("destino o tamano permitido "+target)
    # Un segmento que desborda la reserva no pasa ni con un nuevo hash.
    for pos in (160,272):
        bad = bytearray(elf)
        struct.pack_into("<Q",bad,pos,struct.unpack_from("<Q",bad,pos)[0]+PAGE)
        try:
            analyze(bytes(bad),l,h,client,True,False,True)
        except ValueError:
            continue
        raise ValueError("exceso de reserva")
    for pos in changes:
        bad = bytearray(elf)
        bad[pos] ^= 1
        try:
            other,_ = analyze(bytes(bad),l,h,client,True,False,True)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(profile="amd_resident",state="qemu",machine="Q35 TCG 6x2",sha256=sha256(elf),
                  elf_bytes=len(elf),bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],rust_bytes=len(client),user_pages=3,permissions=[],
                  mutations=len(changes)+6,guard_errors=compile_fail(folder,folder/"first"),
                  frozen=False,cpu_w=None,cpu_c=None)
    return header,l,cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    folder = Path(tempfile.mkdtemp(prefix="resident-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    header,l,cases = verify(folder)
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
        check(name,r["cases"][name],blob,status)
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        target.write_bytes((json.dumps(r,indent=2)+"\n").encode("ascii"))
    print("GREEN QEMU residente",len(cases),"casos. Sin metal ni DMA.")


if __name__=="__main__":
    main()
