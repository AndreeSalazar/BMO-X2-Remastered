"""Q35 con firma Vermeer, MADT de doce CPU y servicios solo en el BSP."""
import argparse
import json
import re
import tempfile
from pathlib import Path

from tools.core.qmp import registers
from tools.input.input_bench import boot, inspect, verify_trace
from tools.input.input_inventory import configure
from tools.platform.platform_contract import PAGE, ROOT, require, sha256
from tools.services.unified_bench import build, workload
from tools.services.unified_contract import observe

REPORT = ROOT/"Reports/parked.json"
REJECT = {"vendor":"KA!", "signature":"K!", "short":"KA!", "extra":"KA!",
          "duplicate":"KA!", "flags":"KA!", "no_syscall":"K!"}
FIELDS = ("debug","services","invalidations","received","reader_digest","seed",
          "authorized","rejected_dma","controller_recoveries","denied","cancelled")
GEOMETRY = "12,sockets=1,cores=6,threads=2"


def machine(args, name, bridge):
    args = configure(args,name,bridge)
    args[args.index("-smp")+1] = {"short":"11","extra":"13"}.get(name,GEOMETRY)
    vendor = "GenuineIntel" if name=="vendor" else "AuthenticAMD"
    model = 32 if name=="signature" else 33
    args[args.index("-cpu")+1] = (f"qemu64,vendor={vendor},family=25,model={model},stepping=2,"
                                 "level=13,xlevel=0x8000001e"+(",-syscall" if name=="no_syscall" else ""))
    return args


def topology(m):
    cpus = m.command("query-cpus-fast")
    require(sorted(c["cpu-index"] for c in cpus)==list(range(12)),"cantidad de procesadores")
    ids = []
    for cpu in sorted(cpus,key=lambda c:c["cpu-index"]):
        props = cpu["props"]
        i = cpu["cpu-index"]
        require(props["socket-id"]==0 and (props["core-id"],props["thread-id"])==divmod(i,2),
                "geometria de QMP")
        ids.append(m.command("qom-get",path=cpu["qom-path"],property="apic-id"))
    require(all(type(i) is int for i in ids) and ids==list(range(12)),"identidades APIC de QMP")
    return ids


def parked(m,ids=None):
    state = {}
    if ids is None:
        ids = topology(m)
    for i in ids[1:]:
        regs = registers(m,i)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        require("CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x200
                and 0<reg("RIP")<2**32,"AP activo "+str(i))
        state[i] = reg("RIP"),reg("RSP"),reg("CR3")
    registers(m,0)
    return state


def probes(image, labels, pin):
    cases = workload(image,labels)
    names = {v["negative"] for v in pin["modules"].values()}
    names.update(("recovery","combined","cancel_after","worker_usb","preempt","no_receipt"))
    tests = {k:cases[k] for k in sorted(names-REJECT.keys())}
    tests.update(dict.fromkeys(REJECT,image))
    start = labels["inventory.cpu"]-9*PAGE
    for key,offset,before,after in (("duplicate",13,"0fb64603","31c09090"),
                                    ("flags",5,"837e0401","837e0001")):
        pos = start+offset
        end = pos+len(before)//2
        require(image[pos:end].hex()==before,"cambio de control "+key)
        tests[key] = image[:pos]+bytes.fromhex(after)+image[end:]
    return tests


def exercise(folder, name, image, labels, report):
    def capture(m,c,p):
        if name in REJECT:
            regs = registers(m,0)
            debug = (c/"debug.log").read_text("ascii")
            require(debug==REJECT[name] and "HLT=1" in regs and "CPL=0" in regs,name+" "+debug)
            return dict(debug=debug,authorized=False)
        before = parked(m)
        row = inspect(m,c,p,name,labels)
        observe(m,c,row,labels)
        require(parked(m)==before,name+" cambio de AP")
        return row
    case = folder/name
    row = boot(case,image,capture,True,configure_machine=machine,parked=True)
    verify_trace(case,"bad_sum" if name in REJECT else name,row)
    if name=="persistent":
        report["sample"] = {k:row[k] for k in ("idle","load","irq_count")}
        check_sample(report["sample"])
    return {k:row[k] for k in FIELDS if k in row}


def check_sample(sample):
    require(sample["irq_count"]>0 and sample["idle"]["ticks"]>0 and
            sample["load"]["cycles"]==1024,"reloj, IRQ o carga insuficiente")
    for key in ("idle","load"):
        row = sample[key]
        cpu = row["qemu_cpu_seconds"]
        require(row["wall_seconds"]>0 and (cpu is None or cpu>=0),"coste de CPU")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin = manifest["parked"]
    require(pin["clients"]==manifest["unified"]["clients"],"clientes distintos")
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="parked-",dir=host))
    print(folder,flush=True)
    report,image,labels,_ = build(folder,manifest,parked=True)
    report.update(machine="Q35 TCG 128 MiB, AuthenticAMD 00a20f12, 6x2, xHCI con puente",
                  bsp=0, ap_ids=list(range(1,12)), image_sha256=sha256(image), cases={})
    original = json.loads((ROOT/"Reports/unified.json").read_bytes())["cases"]
    for name,blob in probes(image,labels,pin).items():
        if name in REJECT:
            expected = dict(debug=REJECT[name],authorized=False,invalidations=0,rejected_dma=[])
        else:
            expected = {k:original[name][k] for k in FIELDS if k in original[name]}
        if not args.review:
            actual = exercise(folder,name,blob,labels,report)
            require(actual==expected,f"{name} {actual} != {expected}")
            print(name,actual["debug"],flush=True)
        report["cases"][name] = dict(image_sha256=sha256(blob),**(expected if args.review else actual))
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        check_sample(saved["sample"])
        require(all(saved[k]==v for k,v in report.items() if k not in ("nasm","rustc","qemu")),
                "evidencia de BSP distinta")
    else:
        target = REPORT if args.record else folder/"parked.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU BSP",len(report["cases"]),"casos")


if __name__=="__main__":
    main()
