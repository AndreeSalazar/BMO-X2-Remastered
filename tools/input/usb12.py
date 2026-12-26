"""Sonda 12. Barrera unica de retirada en Q35 directo. Sin instalador."""
import argparse
import json
import re
import struct
import tempfile
import time

from pathlib import Path

from tools.amd.parked_bench import machine, topology
from tools.core.qmp import registers
from tools.input import usb11 as lab
from tools.input.input_bench import boot, inspect, verify_trace
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

REPORT = ROOT/"Reports/usb12.json"
MISSING = {"lost_ack":1,"lost_one":0x7ff,"stale_ack":2}
EARLY = ("bad_rid","alias_mmio")
ACTIVE = ("silent","quota","no_msi")
CLOSE = ("restart","reader_dma","driver_spin","reader_mmio","reader_kernel","reader_spin",
         "stale_dma","no_receipt","stale_reopen","stale_final","reader_twice","dma_pending",
         "combined",*lab.CHANGED)


def variants(image,l):
    all_tests = lab.cases(image,l)
    tests = {k:all_tests[k] for k in (*CLOSE,*lab.DENY,*EARLY,*ACTIVE)}
    # Desviar los acuses a la mascara de entrada. Acortar solo la espera del BSP.
    bad = bytearray(tests["reader_dma"])
    pc = PAGE+l["remote_ap.ack"]
    require(bad[pc:pc+4]==bytes.fromhex("f00fab1d"),"acuse")
    struct.pack_into("<i",bad,pc+4,l["remote_ready"]-l["remote_ap.ack"]-8)
    pos = PAGE+l["remote_close.wait"]-4
    require(struct.unpack_from("<I",bad,pos)==(0x1000000,),"plazo")
    struct.pack_into("<I",bad,pos,0x10000)
    tests["lost_ack"] = bytes(bad)
    # Retirar solo al AP 11 despues de publicar su entrada.
    bad = bytearray(tests["reader_dma"])
    pos = PAGE+l["remote_ap.wait"]
    delta = l["remote_ap.halt"]-l["remote_ap.wait"]-5
    require(bad[pos:pos+6]==bytes.fromhex("84c97502f390") and 0<delta<128,"espera AP")
    bad[pos:pos+6] = bytes.fromhex("80fb0b74")+bytes([delta,0x90])
    struct.pack_into("<I",bad,PAGE+l["remote_close.wait"]-4,0x40000)
    tests["lost_one"] = bytes(bad)
    bad = bytearray(tests["reader_dma"])
    bad[PAGE+l["remote_done"]] = 2
    tests["stale_ack"] = bytes(bad)
    return tests


def sample(m,c,l,name):
    m.command("stop")
    ids = topology(m)
    regs = [registers(m,n) for n in ids]
    roots = {int(re.search(r"CR3=([0-9a-fA-F]+)",r)[1],16) for r in regs}
    require(len(roots)==1 and all(not int(re.search(r"CR4=([0-9a-fA-F]+)",r)[1],16)&0x21080
                                 for r in regs),"raices o PCID")
    root = roots.pop()
    base = root-5*PAGE
    def read(off,size):
        path = c/f"read{off}.bin"
        m.command("pmemsave",val=base+off,size=size,filename=path.name)
        return path.read_bytes()
    if "ryzen_dte" in l:
        read(l["devices"],36*PAGE)
    pa,ready,done = struct.unpack("<QII",read(l["remote_root"],16))
    require(pa==root and ready==4095,"raiz publicada")
    if name in CLOSE or name in MISSING:
        require(name=="stale_ack" or all("HLT=1" in r and "CPL=0" in r and
                    f'RIP={H+l["remote_ap.halt"]+1:016x}' in r for r in regs[1:]),"parada AP")
        if name in MISSING:
            require("HLT=1" in regs[0] and done==MISSING[name] and
                    not any(read(11*PAGE+24,48)+read(l["io_pt"],PAGE)),"reciclaje sin acuse")
        else:
            require(done==8191,"barrera incompleta")
    else:
        require(done==0,"acuse anticipado")
    return dict(ready=ready,done=done,shared_root=True)


def execute(folder,name,blob,l,*,after_stop=None):
    if name in lab.DENY:
        lab.execute(folder,name,blob,l)
        return
    def config(args,key,bridge):
        points = [0,l["remote_ap"],l["remote_ap.flush"],l["remote_ap.ack"],l["remote_close.seal"]]
        return machine(args,key,False)+["-trace","enable=pci_cfg_write","-d","exec,nochain",
            "-dfilter",",".join(f"{H+x:#x}+1" for x in points)]
    action = "dma_pending" if name in lab.CHANGED else name
    def capture(m,c,p):
        if name in MISSING:
            for _ in range(300):
                if (c/"debug.log").read_text()=="KP!":
                    break
                time.sleep(.02)
            row = dict(debug=(c/"debug.log").read_text())
        else:
            row = inspect(m,c,p,action,l)
        if name not in EARLY:
            row.update(sample(m,c,l,name))
            if after_stop is not None:
                after_stop(m,c)
        return row
    case = folder/name
    row = boot(case,blob,capture,configure_machine=config)
    if name not in MISSING:
        verify_trace(case,action,row)
    (case/"sample.json").write_text(json.dumps(row),"ascii")
    print(name,row["debug"],row.get("done"),flush=True)


def trace_barrier(trace,l,name):
    aps = set(range(1,12))
    events = [(int(cpu),int(pc,16)-H) for cpu,pc in re.findall(
        r"^Trace (\d+): [0-9a-f]+ \[[0-9a-f]+/([0-9a-f]+)/",trace,re.M)]
    require(events and events[0]==(0,0),"entrada")
    expect = [l["remote_ap"]]
    if name in CLOSE or name in ("lost_ack","lost_one"):
        expect += [l["remote_ap.flush"],l["remote_ap.ack"]]
    for n in aps:
        want = expect[:1] if name=="lost_one" and n==11 else expect
        require([pc for cpu,pc in events if cpu==n]==want,"traza AP "+str(n))
    if name in CLOSE:
        require(events[-1]==(0,l["remote_close.seal"]),"cierre antes del ultimo acuse")
    require(len(events)==1+len(aps)*len(expect)+int(name in CLOSE)-2*int(name=="lost_one"),"ejecucion extra")


def physical(manifest):
    from tools.platform.dte_plan import layout,measure
    from tools.amd.group_reservation import exercise_handoff
    limits = lab.physical_limits(manifest)
    group = limits["group"]
    require(group==[65,11008,11009,11011,11012],"grupo fisico")
    budget = manifest["usb12"]["data_bytes"]
    other = budget-PAGE
    # Barrido contrafactual, sin programar puentes. Conservar cada funcion.
    plans = {}
    for n in (1,2,4,8):
        def members(bus):
            return [group[0]]+[bus*256+(rid&255) for rid in group[1:]]
        size,bus = min((layout(members(b),n)["bytes"],b) for b in range(1,256))
        require(measure(members(bus),n)["bytes"]==size and size+other>budget,"coste DTE")
        plans[str(n)] = dict(bus=bus,dte_bytes=size,total_bytes=other+size)
    return dict(**limits,hypothetical=plans,other_bytes=other,segment_support_verified=False,
                handoff=exercise_handoff(tuple(group)))


def build(folder,manifest,reserve=False):
    profile = "usb13" if reserve else "usb12"
    pin = manifest[profile]
    for n in ("first","second"):
        dest = folder/n
        dest.mkdir()
        image,clients,l = assemble(dest,probe12=True,probe13=reserve)
        deps = dependencies(dest)
        contract,listing = analyze(image,clients,l,deps)
        require(contract==pin and listing==(ROOT/pin["sites"]).read_bytes(),"contrato "+profile)
    require(pin["clients"]==manifest["input_pair"]["clients"] and pin["bytes"]<=8192 and
            pin["critical_bytes"]<=4096 and pin["data_bytes"]==(200704 if reserve else 57344),"cuota o clientes")
    tests = variants(image,l)
    require(all(m["negative"] in tests for m in pin["modules"].values()),"negativos")
    changes = [l[k]+PAGE+int(k in ("remote_start","remote_close","remote_ap.flush","remote_start.next")) for k in ("remote_start","remote_start.next","remote_start.wait",
        "remote_ap","remote_ap.flush","remote_ap.ack","remote_close","remote_close.wait",
        "remote_close.seal","remote_done","channel_close","mp_response")]
    if reserve:
        # Longitud de carga, inicio y fin de cada uno de los ocho segmentos.
        changes += [64+3*56+32,64+3*56+40,PAGE+l["domain_launch"]+43,
                    PAGE+l["map_reader"]+23,PAGE+l["domain_ready"]+41]
        for page in (0,7,30,31,32,33,34,35,36):
            if page:
                changes.append((7+page)*PAGE-1)
            if page<36:
                changes.append((7+page)*PAGE)
    for pos in changes:
        bad = bytearray(image)
        bad[pos] ^= 1
        try:
            analyze(bytes(bad),clients,l,deps)
        except ValueError:
            continue
        raise ValueError("mutacion aceptada "+str(pos))
    files = {"limine.conf":deps["kernel/boot/limine.conf"],"EFI/BOOT/BOOTX64.EFI":manifest["bootloader"]["efi_sha256"]}
    return dict(profile=profile,state="qemu",metal=False,frozen=False,permissions_metal=[],
                physical=lab.physical_limits(manifest) if reserve else physical(manifest),clients=pin["clients"],image_sha256=sha256(image),
                code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                mutations=len(changes),files=files,first_close=list(CLOSE),cases={}),l,tests


def expected(name,blob,original):
    if name in MISSING:
        return dict(debug="KP!",image_sha256=sha256(blob),command=[1026,6,1024],
                    ready=4095,done=MISSING[name],shared_root=True)
    row = lab.reference(name,blob,original)
    if name not in lab.DENY:
        row.pop("parked")
    if name not in lab.DENY and name not in EARLY:
        row.update(ready=4095,done=8191 if name in CLOSE else 0,shared_root=True)
    return row


def audit(case,name,blob,l,row,files):
    if name not in MISSING:
        lab.audit(case,name,blob,l,row,files)
    if name in lab.DENY:
        return
    if name in EARLY:
        require((case/"trace").read_text().count("Trace ")==1,"AP antes de validar RID")
        return
    trace = (case/"trace").read_text("ascii")
    trace_barrier(trace,l,name)
    if name in MISSING:
        esp = case/"esp"
        require({p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}
                ==dict(files,**{"entry.elf":sha256(blob)}) and (case/"debug.log").read_text()=="KP!"
                and lab.commands(trace)==[("00:05.0",v) for v in row["command"]]
                and trace.count("amdvi_pages_inval")==1,"reciclaje tras perdida")
        sample_row = json.loads((case/"sample.json").read_bytes())
        require(sample_row=={k:row[k] for k in ("debug","ready","done","shared_root")} and
                (case/f"read{11*PAGE+24}.bin").read_bytes()==bytes(48)
                and (case/f"read{l['io_pt']}.bin").read_bytes()==bytes(PAGE),"hojas tras perdida")
    root,ready,done = struct.unpack("<QII",(case/f'read{l["remote_root"]}.bin').read_bytes())
    require(root and not root%PAGE and (ready,done)==(row["ready"],row["done"]),"mascaras")
    if name in MISSING:
        # Solo se verifica el orden de la traza contra el destino esperado.
        from tools.input.input_dma import verify_order
        completion = dict(address=hex(root-4*PAGE+504),observed=64,stopped_at=0)
        verify_order(trace,"reader_dma",dict(completion=completion,invalidations=1))


def run_probe(profile,report_file,description,prepare,check_case):
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    parser.add_argument("--review-run",type=Path)
    args = parser.parse_args()
    require(not (args.review and args.review_run),"modos")
    folder = Path(tempfile.mkdtemp(prefix=profile+"-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    report,l,tests = prepare(folder,json.loads((ROOT/"kernel/manifest.json").read_bytes()))
    original = json.loads((ROOT/"Reports/input.json").read_bytes())["cases"]
    for name,blob in tests.items():
        row = expected(name,blob,original)
        if not args.review:
            if not args.review_run:
                execute(folder,name,blob,l)
            check_case((args.review_run or folder)/name,name,blob,l,row,report["files"])
        report["cases"][name] = row
    if args.review:
        require(json.loads(report_file.read_bytes())==report,"informe "+profile)
    else:
        target = report_file if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print(profile,"Q35",len(tests),"casos.",len(CLOSE),"barreras. ROJO METAL. No instalar.")


def main():
    run_probe("usb12",REPORT,__doc__,build,audit)


if __name__=="__main__":
    main()
