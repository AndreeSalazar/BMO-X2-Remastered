"""Sonda 11. Driver y lector Rust en Q35 directo. Sin instalacion en placa."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.retirement import sites, trace_users
from tools.amd.parked_bench import machine, parked
from tools.core.qmp import registers
from tools.input.input_bench import boot, inspect, verify_rejection, verify_trace
from tools.input.input_contract import analyze, assemble, dependencies, variants
from tools.metal.usb_b_controls import group
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

REPORT = ROOT/"Reports/usb11.json"
GROUPS = {"usb_b":[0,1,3,4],"usb_b_missing":[0,1,3],"usb_b_extra":[0,1,3,4,5]}
DENY = {**dict.fromkeys(GROUPS,"KP!"),"sibling7":"KP!","sibling1":"KP!","multifunction":"KP!",
        "bare":"KP!","short":"KA!","no_syscall":"K!"}
CHANGED = {"changed_model":("reset_only.recheck",2,0xffffffff),
           "busy":("reset_only.recheck",17,0x404),"new_sibling":("reset_only.sibling",8,0x12341b36)}
NAMES = ("persistent","restart","reader_dma","driver_spin","reader_mmio","reader_kernel","reader_spin",
         "stale_dma","no_receipt","stale_reopen","stale_final","silent","quota","reader_twice","dma_pending",
         "no_msi","bad_rid","alias_mmio","combined","relocated","repeat")


def cases(image,l):
    controls = variants(image,l)
    tests = {n:controls.get(n,image) for n in (*NAMES,*DENY)}
    for name,(label,delta,value) in CHANGED.items():
        pc = l[label]+delta
        pos = pc-9*PAGE
        # Conservar la baja forzada del driver sin simular Transactions Pending.
        end = l["reset_only.pending"]-9*PAGE
        source = controls["dma_pending"][:end-5]+image[end-5:end]+controls["dma_pending"][end:]
        require(source[pos:pos+5]==b"\xe8"+struct.pack("<i",l["pci_read"]-pc-5),label)
        tests[name] = source[:pos]+b"\xb8"+struct.pack("<I",value)+source[pos+5:]
    return tests


LOCAL = ("reader_dma","new_sibling","no_receipt","stale_reopen")


def execute(folder,name,blob,l,*,local=False):
    case = folder/name
    def config(args,key,bridge):
        args = machine(args,key,key in GROUPS)
        if key=="bare":
            args[args.index("-cpu")+1] += ",-hypervisor"
        if key.startswith("sibling") or key=="multifunction":
            i = next(j for j,arg in enumerate(args) if str(arg).startswith("qemu-xhci,"))
            args[i] += ",multifunction=on"
            if key.startswith("sibling"):
                args.extend(["-device","pci-testdev,id=sibling,addr=05."+key[-1]])
        span = 2*PAGE if local else 1
        return args+["-trace","enable=pci_cfg_write","-d","exec,nochain","-dfilter",f"{H:#x}+{span}"]
    action = "dma_pending" if name in CHANGED else "persistent" if name=="repeat" else name
    def capture(m,c,p):
        if name in DENY:
            regs = registers(m,0)
            marker = (c/"debug.log").read_text("ascii")
            require(marker==DENY[name] and "CPL=0" in regs and "HLT=1" in regs,name+" "+marker)
            row = dict(debug=marker,authorized=False)
            if name in GROUPS:
                row["functions"] = group(m)
            elif name.startswith("sibling") or name=="multifunction":
                row["functions"] = sorted(d["function"] for d in m.command("query-pci")[0]["devices"]
                                          if d["slot"]==5)
            return row
        before = parked(m)
        row = inspect(m,c,p,action,l)
        require(parked(m)==before,"AP activo")
        if local:
            m.command("stop")
            points = sites(blob,l)
            regs = registers(m,0)
            root = int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)
            base = int(row["completion"]["address"],16)-PAGE-504
            require(root==base+5*PAGE and all(ap[2]!=root for ap in before.values())
                    and "CPL=0" in regs and "HLT=1" in regs and f"RIP={H+points[-1]+1:016x}" in regs
                    and not int(re.search(r"CR4=([0-9a-fA-F]+)",regs)[1],16)&(1<<17),"cierre BSP")
            for index in (11,17):
                m.command("pmemsave",val=base+index*PAGE,size=PAGE,filename=f"empty{index}.bin")
                require((c/f"empty{index}.bin").read_bytes()==bytes(PAGE),"hojas residuales")
        row["parked"] = sorted(before)
        return row
    row = boot(case,blob,capture,configure_machine=config)
    trace = (case/"trace").read_text("ascii")
    if name in DENY:
        verify_rejection(trace)
    else:
        verify_trace(case,action,row)
    if local:
        trace_users(trace,sites(blob,l))
    (case/"sample.json").write_text(json.dumps(row),"ascii")
    print(name,row["debug"],flush=True)


def commands(trace):
    # Ignorar solo la configuracion de OVMF anterior a _start.
    marker = f"/{H:x}/"
    require(trace.count(marker)==1 and "pci_cfg_write" in trace.split(marker)[0],"entrada ausente")
    body = trace.split(marker)[1]
    writes = [s for s in body.splitlines() if "pci_cfg_write" in s]
    matches = [re.fullmatch(r"pci_cfg_write qemu-xhci (00:0[56]\.0) @0x4 <- (0x[0-9a-f]+)",s)
               for s in writes]
    require(all(matches),"escritura PCI fuera de Command")
    return [(m[1],int(m[2],16)) for m in matches]


def expected_writes(name):
    if name in DENY or name in ("bad_rid","alias_mmio"):
        return []
    start = [0x402,6]
    stop = start+[0x400]
    restart = stop+start
    if name in CHANGED or name in ("dma_pending","stale_dma"):
        return stop+[0x400]
    if name in ("reader_dma","reader_kernel","reader_mmio","reader_spin"):
        return stop
    if name in ("restart","combined"):
        return restart
    if name in ("driver_spin","stale_reopen"):
        return stop+[0x402,0x400]
    return {"no_msi":[0x402],"no_receipt":[0x402,0x400],"reader_twice":restart+[0x400],
            "stale_final":restart+[0x400,0x400]}.get(name,start)


FIELDS = ("debug","reader_words","reader_digest","seed","received","invalidations","handles",
          "user_leaves","dma_leaves","cancelled","rejected_dma","authorized","controller_recoveries")


def reference(name,blob,original):
    if name in DENY:
        data = dict(debug=DENY[name],authorized=False)
        if name in GROUPS:
            data["functions"] = GROUPS[name]
        elif name.startswith("sibling") or name=="multifunction":
            data["functions"] = [0] if name=="multifunction" else [0,int(name[-1])]
    else:
        key = "dma_pending" if name in CHANGED else "persistent" if name=="repeat" else name
        base = original[key]
        data = {k:base[k] for k in FIELDS if k in base}
        data["parked"] = list(range(1,12))
        if "completion" in base:
            data["receipt"] = [base["completion"][k] for k in ("observed","stopped_at")]
    if name in ("persistent","repeat"):
        data["cycles"] = 1024
    return dict(image_sha256=sha256(blob),command=expected_writes(name),**data)


def audit(case,name,blob,l,expected,files,local=False):
    esp = case/"esp"
    require({p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}
            ==dict(files,**{"entry.elf":sha256(blob)}),"archivos "+name)
    row = json.loads((case/"sample.json").read_bytes())
    require(set(row).issuperset(set(expected)-{"image_sha256","command","receipt","cycles"}),"campos "+name)
    trace = (case/"trace").read_text("ascii")
    target = "00:06.0" if name=="relocated" else "00:05.0"
    require(commands(trace)==[(target,value) for value in expected["command"]],"Command "+name)
    if name in DENY:
        verify_rejection(trace)
    else:
        verify_trace(case,"dma_pending" if name in CHANGED else name,row)
    if "receipt" in expected:
        row["receipt"] = [row["completion"][k] for k in ("observed","stopped_at")]
        require(row["hardware"]["bdf"]==target,"RID "+name)
    if "cycles" in expected:
        row["cycles"] = row["load"]["cycles"]
        require(row["irq_count"]>0 and row["sent"]==row["received"]==2576,"carga "+name)
    require((case/"debug.log").read_text("ascii")==expected["debug"] and
            all(row[k]==v for k,v in expected.items() if k not in ("image_sha256","command")),"muestra "+name)
    if local:
        trace_users(trace,sites(blob,l))
        require(all((case/f"empty{i}.bin").read_bytes()==bytes(PAGE) for i in (11,17))
                and row["handles"]==row["user_leaves"]==row["dma_leaves"]==0,"retiro "+name)


def physical_limits(manifest):
    from tools.amd.topology_gate import check_active, read
    from tools.amd.ryzen_inventory import review
    record = read("metal-839d0ab")
    check_active(record,manifest)
    branch = review()["branches"][1]
    rid = int(record["observed"]["rid_model"][0],16)
    dte = read("pci-host")["dte"]
    from tools.platform.dte_plan import measure, PER_PAGE
    capacity = PAGE//dte["entry_bytes"]
    require(capacity==PER_PAGE,"ancho DTE")
    plans = {str(n):measure(branch["members"],n)["bytes"] for n in (1,2,4,8)}
    require(min(plans.values())>manifest["usb11"]["data_bytes"],"revisar coste de grupo")
    require(rid==branch["usb"]==0x2b03 and rid>=capacity and not branch["private"]
            and not branch["acs_verified"] and not record["exclusive"],"revisar plataforma")
    return dict(rid=rid,covered_rids=capacity,group=branch["members"],bme=record["observed"]["group_bme"][1],
                group_dte_bytes=plans,host_model_bytes=dte["minimum_model_bytes"],exclusive=False,installable=False)


def build(folder,manifest):
    pin = manifest["usb11"]
    for name in ("first","second"):
        dest = folder/name
        dest.mkdir()
        image,clients,l = assemble(dest,probe11=True)
        deps = dependencies(dest)
        contract,listing = analyze(image,clients,l,deps)
        require(contract==pin and listing==(ROOT/pin["sites"]).read_bytes(),"contrato 11")
    require(pin["clients"]==manifest["input_pair"]["clients"] and pin["bytes"]<=8192 and
            pin["critical_bytes"]<=4096 and pin["data_bytes"]<=57344,"clientes o cuota")
    tests = cases(image,l)
    require(all(m["negative"] in tests for m in pin["modules"].values()),"negativos")
    keys = ("find_usb","find_usb.sibling","reset_only.recheck","reset_only.sibling","reset_only.pending",
            "inventory.parked","inventory.cpu","check_windows.receipt")
    changes = [l[k]-9*PAGE for k in keys]+[68,3*PAGE+16,10*PAGE+16,PAGE+l["terminal"]]
    for pos in changes:
        bad = bytearray(image)
        bad[pos] ^= 1
        try:
            mutated,_ = analyze(bytes(bad),clients,l,deps)
        except ValueError:
            continue
        require(mutated!=pin,"mutacion aceptada")
    files = {"limine.conf":deps["kernel/boot/limine.conf"],"EFI/BOOT/BOOTX64.EFI":manifest["bootloader"]["efi_sha256"]}
    return dict(profile="usb11",state="qemu",metal=False,frozen=False,permissions_metal=[],
                remote_ack_verified=False,physical=physical_limits(manifest),clients=pin["clients"],
                code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                mutations=len(changes),files=files,local_cases=list(LOCAL),terminal_sites=sites(image,l)),l,tests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    parser.add_argument("--review-run",type=Path)
    args = parser.parse_args()
    require(not (args.review and args.review_run),"modos")
    folder = Path(tempfile.mkdtemp(prefix="usb11-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    report,l,tests = build(folder,json.loads((ROOT/"kernel/manifest.json").read_bytes()))
    original = json.loads((ROOT/"Reports/input.json").read_bytes())["cases"]
    source = args.review_run or folder
    report["cases"] = {}
    for name,blob in tests.items():
        row = reference(name,blob,original)
        if not args.review:
            for local in ((False,True) if name in LOCAL else (False,)):
                base = source/"local" if local else source
                if not args.review_run:
                    execute(base,name,blob,l,local=local)
                audit(base/name,name,blob,l,row,report["files"],local)
        report["cases"][name] = row
    if args.review:
        require(json.loads(REPORT.read_bytes())==report,"informe USB 11 distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN Q35 USB 11",len(tests),"casos y",len(LOCAL),"retiros locales. ROJO METAL. No instalar.")


if __name__=="__main__":
    main()
