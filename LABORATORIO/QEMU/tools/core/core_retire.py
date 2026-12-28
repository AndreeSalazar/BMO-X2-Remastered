"""Retirar usb13 en un solo arranque Q35 con el lector original."""
import argparse
import json
import re
import struct
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from tools.amd.parked_bench import machine
from tools.amd.retirement import sites
from tools.core import core_guard, core_lock
from tools.core.qmp import registers
from tools.input import usb11, usb13
from tools.input.input_bench import boot, verify_trace
from tools.input.input_dma import capture as dma_capture
from tools.platform.platform_contract import H, PAGE, ROOT, LLVM, require, run, sha256

REPORT = ROOT/"Reports/core-retire.json"
HANDLES = ("domain_handle","tx","rx","cancel_grant","mail")


def snapshot(m,case,phase,labels,layout=core_guard.USB13):
    (case/phase).mkdir()
    sample = core_guard.snapshot(m,case,phase+"/",layout)
    base = sample["control"][0]["CR3"]-5*PAGE
    def read(n):
        name = f"{phase}/page-{n}.bin"
        m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename=name)
        page = (case/name).read_bytes()
        require(len(page)==PAGE,"pagina incompleta")
        return page

    state = read(1)
    def field(key,kind="Q"):
        return struct.unpack_from("<"+kind,state,labels[key]-PAGE)[0]
    driver, reader = read(13), read(layout.io+3)
    count, = struct.unpack_from("<Q",reader)
    require(count <= 128,"diario desbordado")
    sample.update(reader_sha256=sha256(read(layout.io+2)[:1032]), root=field("remote_root"),
                  ready=field("remote_ready","I"), done=field("remote_done","I"),
                  generation=field("generation","B"), closed=field("closed","B"),
                  grants={k:field(k) for k in HANDLES}, receipt=field("dma_receipt"),
                  journal=list(struct.unpack_from(f"<{count}Q",reader,256)),
                  device_status=struct.unpack_from("<I",driver)[0],
                  debug=(case/"debug.log").read_text("ascii"))
    dma = {"hardware":{"rid":40}}
    dma_capture("exhaust",dma,base,read)
    require(dma["completion"]["observed"]==sample["receipt"],"recibo de otra direccion")
    return sample


def trace_events(trace, points):
    # Conservar el orden entre PCI, recibos AMD-Vi y bloques de CPU.
    events = []
    for line in trace.splitlines():
        if line.startswith("Trace "):
            match = re.match(r"Trace (\d+): [0-9a-f]+ \[[0-9a-f]+/([0-9a-f]+)/",line)
            require(match is not None,"traza TCG incompleta")
            pc = int(match[2],16)-H
            require(pc in points,"bloque no solicitado")
            events.append([points[pc],int(match[1])])
        elif events and line.startswith("pci_cfg_write "):
            events.append(["pci",int(line.split()[-1],16)])
        elif line.startswith("amdvi_completion_wait "):
            events.append(["receipt",int(line.split()[-1],16)])
    return events


def verify_barrier(events):
    require(len(events)==42 and events[-1]==["remote_close.seal",0],"sello de retirada")
    require(events[:2]==[["start",0],["pci",0x402]],"entrada PCI")
    require(sorted(events[2:13])==[["remote_ap",i] for i in range(1,12)],"entrada AP")
    require(events[13:18]==[["receipt",32],["pci",6],["retire_driver",0],["pci",0x400],
                            ["receipt",64]],"primera baja")
    require(events[18]==["channel_close",0],"recarga del BSP")
    pending = {i:["remote_ap.flush","remote_ap.ack"] for i in range(1,12)}
    for label,cpu in events[19:41]:
        require(cpu in pending and pending[cpu] and pending[cpu].pop(0)==label,"orden de acuse AP")
    require(not any(pending.values()),"falta un acuse")


def verify_order(events):
    verify_barrier(events[:42])
    require(events[41:]==[["remote_close.seal",0],["pci",0x402],["receipt",96],["dma_reopen",0],
                          ["pci",6],["retire_driver",0],["pci",0x400],["receipt",128],
                          ["channel_close",0],["terminal",0],["terminal_reload",0]],
            "reapertura o cierre final fuera de orden")


def capture_retirement(m, case, labels, inspect, marker):
    def debug():
        return (case/"debug.log").read_text("ascii")

    def wait_for(mask):
        end = time.monotonic()+20
        while time.monotonic() < end:
            m.command("stop")
            regs = registers(m,0)
            if "HLT=1" in regs and f'RIP={H+labels["device_resume"]:016x}' in regs:
                if m.memory(0x402028,"w") == mask:
                    return
            m.command("cont")
            time.sleep(.03)
        raise ValueError(f"espera de puertos {mask}: "+debug())

    wait_for(3)
    before = inspect(m,case,"before",labels)
    print("activo",debug(),flush=True)
    m.command("device_del",id="kbd")
    m.command("cont")
    wait_for(2)
    print("sin teclado",debug(),flush=True)
    m.command("device_add",driver="usb-kbd",id="slow",bus="input_xhci.0",port="1",usb_version=1)
    m.command("cont")
    end = time.monotonic()+20
    while time.monotonic() < end and not debug().endswith(("Z","!")):
        time.sleep(.05)
    require(debug()==marker,"sin cierre terminal "+debug())
    m.command("stop")
    for i in range(12):
        regs = registers(m,i)
        halt = labels["remote_ap.halt" if i else "domain_stop.halt"]
        require("HLT=1" in regs and "CPL=0" in regs and f"RIP={H+halt+1:016x}" in regs,
                "CPU fuera de su parada "+str(i))
    after = inspect(m,case,"after",labels)
    return dict(before=before,after=after)


def trial(folder, image, labels):
    points = {labels[k]:k for k in ("remote_ap","remote_ap.flush","remote_ap.ack",
                                    "remote_close.seal","retire_driver","channel_close",
                                    "dma_reopen","terminal")}
    points[0] = "start"
    points[sites(image,labels)[3]] = "terminal_reload"
    def config(args, key, bridge):
        return machine(args,key,False)+["-trace","enable=pci_cfg_write","-d","exec,nochain",
            "-dfilter",",".join(f"{H+x:#x}+1" for x in points)]

    def capture(m, case, proc):
        def inspect(m,case,phase,l):
            sample = snapshot(m,case,phase,l)
            core_guard.verify_sample(sample,image,phase=="after")
            return sample
        return capture_retirement(m,case,labels,inspect,"KQRZ")

    case = folder/"retire"
    result = boot(case,image,capture,configure_machine=config)
    esp = case/"esp"
    core_lock.check_image("usb13",(esp/"entry.elf").read_bytes())
    result["files"] = {p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}
    trace = (case/"trace").read_text("ascii")
    result["events"] = trace_events(trace,points)
    base = result["before"]["root"]-5*PAGE
    dma = dict(hardware={"bdf":"00:05.0"},completion=dict(address=hex(base+PAGE+504),
               observed=result["after"]["receipt"],stopped_at=0),frames=[base+53*PAGE,base+56*PAGE])
    verify_trace(case,"exhaust",dma)
    result["dma"] = dma
    require(usb11.commands(trace)==[("00:05.0",v) for v in (0x402,6,0x400)*2],"otra escritura PCI")
    return result


def verify(result, image, header):
    core_lock.check_image("usb13",image)
    require(result["files"] == dict(header["files"], **{"entry.elf":sha256(image)}),"ESP distinta")
    reader = header["clients"]["reader"]
    require(reader["bytes"]==1032 and sha256(image[45*PAGE:45*PAGE+1032])==reader["sha256"],
            "lector distinto en el ELF")
    before, after = result["before"],result["after"]
    for phase, retired in ((before,False),(after,True)):
        core_guard.verify_sample(phase,image,retired)
        require(phase["reader_sha256"]==reader["sha256"],"lector distinto en RAM")
        require(phase["root"]==phase["control"][0]["CR3"]==before["root"],"raiz distinta")
        require(phase["ready"]==0xfff and phase["done"]==(0x1fff if retired else 0),
                "barrera incompleta o adelantada")
    for sample, expected in ((before,("K",1,0,32,0x90)),(after,("KQRZ",2,2,128,0xe0000036))):
        require(tuple(sample[k] for k in ("debug","generation","closed","receipt","device_status"))
                ==expected,"fase o recibo distinto")
    require(before["grants"]==dict(zip(HANDLES,(0x10003,0x10004,0x10005,0x10006,0)))
            and after["grants"]==dict.fromkeys(HANDLES,0),"permisos residuales")
    first = [0,2**64-1,0x10003]
    require(before["journal"]==first and after["journal"]==first+[0,2**64-1,0x20003],
            "el lector no registro ambas generaciones")
    verify_order(result["events"])
    base = before["root"]-5*PAGE
    require(result["dma"]==dict(hardware={"bdf":"00:05.0"},invalidations=3,rejected_dma=[],
            completion=dict(address=hex(base+PAGE+504),observed=128,stopped_at=0),
            frames=[base+53*PAGE,base+56*PAGE]),"traduccion o recibo DMA")


def negatives(result, image, header):
    rejected = []
    def reject(key, bad):
        try:
            verify(bad,image,header)
        except ValueError:
            rejected.append(key)
            return
        raise ValueError("control aceptado "+key)

    # Solo en HOST. Ninguna de estas copias llega al invitado.
    for key, path, value in (
        ("other_image",("files","entry.elf"),"0"*64),
        ("reader_changed",("after","reader_sha256"),"0"*64),
        ("early_ack",("before","done"),2),
        ("missing_ack",("after","done"),0x17ff),
        ("stale_grant",("after","grants","rx"),0x10005),
        ("user_alias",("after","tables","11","3"),"0x5"),
        ("dma_alias",("after","tables","52","1"),"0x1"),
        ("stale_receipt",("after","receipt"),64),
        ("duplicate_cpu",("after","ids",11),10),
        ("changed_code",("after","critical"),"0"*64),
        ("no_wp",("after","control",11,"CR0"),0)):
        bad = deepcopy(result)
        item = bad
        for part in path[:-1]:
            item = item[part]
        item[path[-1]] = value
        reject(key,bad)
    for name, i, j in (("early_seal",40,41),("early_reopen",43,45)):
        bad = deepcopy(result)
        events = bad["events"]
        events[i],events[j] = events[j],events[i]
        reject(name,bad)
    # Probar el candado en aislamiento, antes de comparar la ESP o el informe.
    try:
        core_lock.check_image("usb13",image[:-1])
    except ValueError:
        rejected.append("truncated_elf")
    else:
        raise ValueError("el candado acepto un ELF truncado")
    return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="core-retire-",dir=host))
    print(folder,flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core_lock.check_manifest(manifest)
    header,labels,_ = usb13.build(folder,manifest)
    image = (folder/"first/entry.elf").read_bytes()
    core_lock.check_image("usb13",image)
    if args.review:
        previous = json.loads(REPORT.read_bytes())
        result = previous["run"]
    else:
        result = trial(folder,image,labels)
    verify(result,image,header)
    rejected = negatives(result,image,header)
    report = dict(profile="usb13",state="qemu",metal=False,frozen=False,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  image_sha256=sha256(image),reader=header["clients"]["reader"],
                  run=result,rejected=rejected)
    if args.review:
        require(report==previous,"informe de retirada distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("CORE usb13 Q35", "revision" if args.review else "ejecucion",
          "12 acuses, una reapertura, baja final local, lector intacto, negativos",len(rejected))


if __name__ == "__main__":
    main()
