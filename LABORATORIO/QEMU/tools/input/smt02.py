"""Retirada del driver con perdida de parejas SMT. Exclusivo de Q35 usb16."""
import argparse
from copy import deepcopy
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_bench import host_check
from tools.core.qmp import registers
from tools.input import cpu02, route02, usb15, usb16
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

REPORT = ROOT/"Reports/smt02.json"
LOST = [f"core_{i}" for i in range(6)]
PRIOR = [f"prior_pair_{i}" for i in range(1,6)]
KEYS = ["retire",*LOST,"even_only","odd_only","bsp_only",*PRIOR]


def geometry(host):
    host_check(host)
    pairs = [[] for _ in range(6)]
    for row in host["rows"]:
        pairs[row["ebx"]&255].append(row["extended"])
    return [sorted(pair) for pair in pairs]


def observe(m,case,phase,l):
    data = route02.observe(m,case,phase,l)
    rows = []
    for cpu in sorted(m.command("query-cpus-fast"),key=lambda item:item["cpu-index"]):
        i = cpu["cpu-index"]
        p = cpu["props"]
        apic = m.command("qom-get",path=cpu["qom-path"],property="apic-id")
        rows.append([i,p["socket-id"],p["core-id"],p["thread-id"],apic])
    data["qmp"] = rows
    if phase=="after":
        # Tras HLT los AP que acusaron conservan el fin de SCASQ, RCX
        # agotado y la raiz recargada. Omitir los punteros del cargador.
        data["halt"] = []
        for ap in range(1,12):
            regs = registers(m,ap)
            def reg(key):
                return int(re.search(r"\b"+key+r"=([0-9a-fA-F]+)",regs)[1],16)
            require("HLT=1" in regs and reg("RIP")==H+l["remote_ap.halt"]+1,"parada AP")
            end = reg("RDI")==H+l["client_pt"]+9*8
            data["halt"].append([ap,reg("RBX"),end,reg("RCX")==0 and reg("RAX")==reg("CR3")])
    return data


def collect():
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    folder = Path(tempfile.mkdtemp(prefix="smt02-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l,files,_ = usb15.build(folder,manifest,"usb16",usb16.LAYOUT)
    return folder,image,l,files,manifest["usb16"]["clients"]["reader"]


def check_flush(image,l):
    # Desde BT hasta HLT solo hay dos salidas de rechazo. Resolver los
    # destinos sobre el ELF enlazado. El acuse debe seguir a MOV CR3.
    first = l["remote_ap.flush"]
    halt = l["remote_ap.halt"]
    ack = l["remote_ap.ack"]
    require(halt==first-3 and ack==first+34 and l["remote_close"]==ack+10
            and l["client_pt"]==11*PAGE and l["remote_done"]==l["remote_ready"]+4
            and PAGE<=l["remote_ready"]<=2*PAGE-8,"limites de baja AP")
    def rel32(field,end):
        return struct.pack("<i",l[field]-first-end)
    def stop(end):
        return struct.pack("<b",halt-first-end)
    code = (bytes.fromhex("f4 eb fd 0fa31d")+rel32("remote_ready",7)+b"\x73"+stop(9)
            +bytes.fromhex("488d3d")+rel32("client_pt",16)
            +bytes.fromhex("31c0 b909000000 f348af 75")+stop(28)
            +bytes.fromhex("0f20d8 0f22d8 f00fab1d")+rel32("remote_done",42)+b"\xeb"+stop(44))
    require(image[PAGE+halt:PAGE+l["remote_close"]]==code,"secuencia de baja AP")
    return sha256(code)


def expected(key,pairs):
    # Oraculo independiente de las mascaras inyectadas por usb16.
    aps = set(range(1,12))
    if key in PRIOR:
        prior = pairs[1+PRIOR.index(key)]
        return 0xfff,0x80000000+sum(1<<i for i in prior),[]
    if key=="retire":
        return 0xfff,0x1fff,sorted(aps)
    if key in LOST:
        missing = set(pairs[LOST.index(key)])
    elif key in ("even_only","odd_only"):
        missing = {pair[int(key=="even_only")] for pair in pairs}
    else:
        require(key=="bsp_only","caso SMT")
        missing = aps
    ready = sum(1<<i for i in set(range(12))-missing)
    return ready,0x80000001 | ready,sorted(aps-missing)


def check_cpu(key,result,pairs):
    before,after = result["before"],result["after"]
    for stage,sample in (("before",before),("after",after)):
        route02.verify_route(sample,key,stage=="after")
        rows = sample["route"]["qmp"]
        require(rows==[[ap,0,core,t,ap] for core,pair in enumerate(pairs)
                       for t,ap in enumerate(pair)],"parejas QMP y CPUID")
        require(sample["ids"]==[r[4] for r in rows],"identidad de CPU")
    require(before["route"]["madt"]==after["route"]["madt"]
            and route02.ownership(before)==route02.ownership(after)
            and before["branch"]==after["branch"],"cambio de rama o MADT")
    ready,done,wanted = expected(key,pairs)
    events = result["events"]
    usb16.verify_order(events,key)
    acks = sorted(cpu for step,cpu in events if step=="remote_ap.ack")
    require(acks==wanted and after["ready"]==ready and after["done"]==done,"acuse SMT")
    halted = after["route"]["halt"]
    require(len(halted)==11,"faltan registros AP")
    for ap,row in enumerate(halted,1):
        require(row[:2]==[ap,ap] and len(row)==4 and row[2] is (ap in wanted)
                and type(row[3]) is bool and (ap not in wanted or row[3]),"fin de SCASQ o CR3")
    ok = key=="retire"
    require(before["ready"]==4095 and before["done"]==0 and before["receipt"]==32
            and before["closed"]==0 and before["debug"]=="K" and before["passes"]==1
            and after["closed"]==1 and after["receipt"]==64 and after["saved_clear"] is True
            and after["debug"]==("KZ" if ok else "K!") and after["passes"]==1+int(ok)
            and after["grants"]==dict.fromkeys(before["grants"],0)
            and len(before["grants"])==5 and not after["tables"]["11"]
            and not after["tables"][str(usb16.LAYOUT.io)],"cierre o permisos SMT")
    return dict(ready=ready,done=done,ack=acks)


def summary(report,host,lab):
    pairs = geometry(host)
    require(report["state"]=="qemu" and report["profile"]=="usb16" and report["target"]=="0.2"
            and report["files"]==lab["files"] and report["pairs"]==pairs
            and report["permissions_metal"]==[] and report["confirmed_intx_metal"] is None
            and report["exclusive"] is False and set(report["cases"])==set(KEYS),"alcance SMT")
    rows = {k:check_cpu(k,report["cases"][k],pairs) for k in KEYS}
    return dict(state="qemu",elf=report["files"]["entry.elf"],pairs=pairs,normal=rows["retire"]["ack"],
                aborted={k:v["done"] for k,v in rows.items() if k!="retire"},
                permissions_metal=[],confirmed_intx_metal=None)


def negatives(cases,image,l,pairs):
    rejected = []
    def deny(name,fn,*args):
        try:
            fn(*args)
        except ValueError:
            rejected.append(name)
            return
        raise ValueError("se acepto "+name)

    # Alterar una copia del ELF en HOST. No arrancar las variantes.
    for name,offset in (("identity",3),("page",12),("count",19),("scan",25),
                        ("reject",27),("cr3",33),("ack",38),("stop",43)):
        other = bytearray(image)
        other[PAGE+l["remote_ap.flush"]+offset] ^= 1
        deny(name,check_flush,bytes(other),l)
    for key,other in zip(KEYS,KEYS[1:]+KEYS[:1]):
        deny("swap_"+key,check_cpu,key,cases[other],pairs)
    for name,key,path,value in (
            ("false_pair","retire",("route","qmp",3,2),0),
            ("other_thread","core_3",("route","qmp",7,3),0),
            ("false_end","core_2",("route","halt",3,2),True),
            ("no_cr3","retire",("route","halt",9,3),False),
            ("wrong_ap","odd_only",("route","halt",2,1),4),
            ("stale_closed","prior_pair_1",("closed",),0),
            ("late_seal","bsp_only",("done",),8191),
            ("rx","even_only",("grants","rx"),0x10005),
            ("prior_scan","prior_pair_4",("passes",),2),
            ("wrong_route","core_5",("route","line"),11)):
        bad = deepcopy(cases[key])
        target = bad["after"]
        for part in path[:-1]:
            target = target[part]
        require(target[path[-1]]!=value,"control vacio")
        target[path[-1]] = value
        deny(name,check_cpu,key,bad,pairs)
    bad = deepcopy(cases["retire"])
    pos = bad["events"].index(["remote_ap.ack",3])
    bad["events"].insert(pos,["remote_ap.ack",3])
    deny("double_ack",check_cpu,"retire",bad,pairs)
    return rejected


def validate(cases,image,l,files,reader):
    host = json.loads((ROOT/"Reports/amd-mp.json").read_bytes())["host"]
    lab = json.loads((ROOT/"Reports/usb16.json").read_bytes())
    pairs = geometry(host)
    require(set(cases)==set(KEYS),"matriz SMT incompleta")
    for key in KEYS:
        usb16.verify(cases[key],image,reader,key)
        check_cpu(key,cases[key],pairs)
    report = dict(target="0.2",profile="usb16",state="qemu",files=files,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  permissions_metal=[],exclusive=False,confirmed_intx_metal=None,pairs=pairs,
                  flush_sha256=check_flush(image,l),reader_sha256=reader["sha256"],
                  rejected=negatives(cases,image,l,pairs),cases=cases)
    summary(report,host,lab)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    folder,image,l,files,reader = collect()
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        cases = saved["cases"]
    else:
        cases = {}
        for key in KEYS:
            result = usb16.trial(folder,image,l,files,key,observe)
            usb16.verify(result,image,reader,key)
            cases[key] = result
    report = validate(cases,image,l,files,reader)
    if args.review:
        require(saved==report,"informe SMT distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(cpu02.encode(report),"ascii",newline="\n")
    print("SMT Q35 usb16. Una retirada, 14 abortos, controles rechazados",len(report["rejected"]))


if __name__=="__main__":
    main()
