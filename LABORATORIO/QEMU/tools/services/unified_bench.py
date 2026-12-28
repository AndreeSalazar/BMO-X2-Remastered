"""Un ELF de Q35 con puente, entrada USB, gestor y dos servicios aislados."""
import argparse
import json
import random
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.input.input_bench import BRIDGE_TOPOLOGIES, boot, inject, inspect, verify_trace
from tools.input.input_contract import analyze, assemble, dependencies, variants
from tools.input.input_review import review
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.core.resources import source_lines
from tools.services.unified_contract import FAULTS, observe
from tools.services.abi_lock import enforce
from tools.services.driver_contract import admission, witnesses

REPORT = ROOT/"Reports/unified.json"


def workload(image, labels):
    probes = variants(image, labels)
    return {"persistent":image, "no_msi":image, **dict.fromkeys(BRIDGE_TOPOLOGIES,image),
            "relocated_restart":probes["restart"], "moved_fault":probes["active_fault"], **probes}


def capture_tasks(folder, image, labels):
    # Solo para observar. Sustituir el salto al marco por HLT con IF=0.
    pos = labels["service_tick"]-5
    off = PAGE+pos
    require(image[off:off+5]==b"\xe9"+struct.pack("<i",labels["worker_frame"]-pos-5),
            "destino de entrada de trabajador")
    probe = image[:off]+b"\xf4"+image[off+1:]
    def capture(m, case, proc):
        def wait(label):
            limit=time.monotonic()+8
            while time.monotonic()<limit:
                regs=m.command("human-monitor-command", **{"command-line":"info registers"})
                if f"RIP={H+label:016x}" in regs and "HLT=1" in regs and "CPL=0" in regs:
                    return regs
                time.sleep(.01)
            raise ValueError("sin parada de inspeccion en " + case.name)
        wait(labels["device_resume"])
        index=int(case.name=="mouse")
        inject(m,2*index)
        regs=wait(pos+1)
        base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
        require(0<base<=2**32-30*PAGE and base%PAGE==0, "base fisica")
        def entries(n):
            m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename="pt.bin")
            return struct.unpack("<512Q",(case/"pt.bin").read_bytes())
        nx=1<<63
        leaves={0:base+22*PAGE+5, 2:nx|base+(25+2*index)*PAGE+7, 4:nx|base+(26+2*index)*PAGE+5}
        for n,value in enumerate(entries(11)):
            require((value & ~0x60 if n in leaves else value)==leaves.get(n,0),"PT del trabajador")
        io=entries(20)
        require(io[1]==0x6000000000000001|base+21*PAGE and sum(bool(e) for e in io)==1,
                "marco DMA fuera del dominio USB")
        high=entries(8)
        for j in range(25,29):
            require(high[j] & ~0x60 == nx|base+j*PAGE+3,"alias supervisor")
        require(m.memory(H+labels["owner"],"b")==3
                and m.memory(H+labels["active_service"])==H+labels["service_slots"]+16*index,
                "dueno activo")
        return dict(sha256=sha256(probe),rx=22,stack=25+index*2,loan=26+index*2,
                    user_leaves=sorted(leaves),dma=21)
    return {key:boot(folder/key,probe,capture,True) for key in ("keyboard","mouse")}


def verify_cases(report, pin, controls, image, labels):
    review(report,pin,controls)
    pos=PAGE+labels["service_tick"]-5
    digest=sha256(image[:pos]+b"\xf4"+image[pos+1:])
    require(report["captures"]=={key:dict(sha256=digest,rx=22,stack=25+i*2,loan=26+i*2,
            user_leaves=[0,2,4],dma=21) for i,key in enumerate(("keyboard","mouse"))},"capturas")
    for name,row in report["cases"].items():
        if "completion" not in row:
            require("services" not in row, "prestamo tras rechazo")
            continue
        require(0<int(row["completion"]["address"],16)-PAGE-504<=2**32-30*PAGE, "extension")
        grants=row["services"]
        if row["debug"].endswith("Z"):
            require(grants==dict(active=0,clean=4),name+" baja")
            continue
        mode=FAULTS.index(name)+1 if name in FAULTS else 0
        require(grants["active"]==2 and grants["fault"]==mode, name+" servicio")
        first=4 if "R" in row["debug"] and name not in ("virgin","queued","paused") else 2
        require(grants["handles"]==[((first+int(mode!=0))<<16)+16,(first<<16)+17],name+" generacion")
        if mode:
            require(row["debug"]==("KP" if mode<=3 else "K") and not row["invalidations"]
                    and row.get("service_cr2")=={1:"0x404000",2:"0x405000",3:"0x406000"}.get(mode)
                    and row["received"]==8 and row["before"]==row["after"], name+" recuperacion")
        expected=[2,0] if first==4 and name not in ("renew_reader","renew_stall") else [2,3]
        if name=="combined":
            expected=[4,0]
        if row["seed"]:
            rng=random.Random(row["seed"])
            for _ in range(1024):
                if rng.getrandbits(1):
                    expected[0]+=2
                else:
                    expected[1]+=3
        require(grants["deliveries"]==expected,name+" entregas distintas")


def build(folder, manifest, parked=False):
    pin=manifest["parked" if parked else "unified"]
    for phase in ("first","repeat"):
        directory=folder/phase
        directory.mkdir()
        image,clients,labels=assemble(directory,True,True,parked)
        deps=dependencies(directory)
        contract,sites=analyze(image,clients,labels,deps)
        require(contract==pin and sites==(ROOT/pin["sites"]).read_bytes(),"ELF fuera de contrato")
    if not parked:
        admission(pin, folder/"first"/"driver.bin")
        enforce(folder,image,labels)
    checks=[68, 2*PAGE+504, 3*PAGE, 6*PAGE+16, 13*PAGE+16, 16*PAGE,
            PAGE+labels["service_slots"], PAGE+labels["idt"]+14*16,
            PAGE+labels["reader_limit"]+4, PAGE+labels["early_tss"]+36]
    for key in (*pin["modules"],"service_reply","service_drop","service_tick","service_gate.run",
                "domain_map.pool","domain_fault.clear_usb","service_done","worker_frame",
                "check_windows.receipt","device_resume","sample_resume"):
        va=labels[key]
        checks.append(va+PAGE if va<PAGE else va-9*PAGE)
    if parked:
        checks.extend(PAGE+labels["_start.cpu"]+delta for delta in (0,7))
        checks.extend(labels[key]-9*PAGE for key in
                      ("inventory.vendor","inventory.clear_lapic","inventory.cpu","inventory.parked"))
    for pos in checks:
        altered=bytearray(image)
        altered[pos]^=1
        try:
            other,_=analyze(bytes(altered),clients,labels,deps)
        except ValueError:
            continue
        require(other!=pin,"mutacion fuera del manifiesto aceptada")
    report=dict(state="qemu",repeat=True,machine="Q35 TCG 128 MiB, BSP, puerto PCIe, xHCI, AMD-Vi, xAPIC y HPET",
                nasm=run("nasm","-v"),rustc=run("rustc","--version"),
                qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                kernel_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                elf_bytes=len(image),reserved_bytes=30*PAGE,clients=pin["clients"],cpu_w=None,cpu_c=None,
                state_page_used=labels["state_end"]-PAGE,state_page_free=2*PAGE-labels["state_end"],
                resume_map_bytes=labels["resume_end"]-labels["driver_limit"],mutations=len(checks))
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador")
    return report,image,labels,json.loads(sites)["controls"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args=parser.parse_args()
    source_lines(ROOT)
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    (ROOT/"build/host").mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="unified-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    report,image,labels,controls=build(folder,manifest)
    if args.review:
        recorded=json.loads(REPORT.read_bytes())
        require(all(recorded[k]==v for k,v in report.items() if k not in ("nasm","rustc","qemu")),
                "costes o controles distintos")
        report=recorded
    else:
        report["captures"]=capture_tasks(folder,image,labels)
        report["cases"]={}
        for name,blob in workload(image,labels).items():
            def capture(m,c,p):
                row=inspect(m,c,p,name,labels)
                observe(m,c,row,labels)
                return row
            row=boot(folder/name,blob,capture,True)
            row["image_sha256"]=sha256(blob)
            verify_trace(folder/name,name,row)
            report["cases"][name]=row
            print(name,row["debug"],flush=True)
    verify_cases(report,manifest["unified"],controls,image,labels)
    witnesses(report["cases"])
    if not args.review:
        target=REPORT if args.record else folder/"unified.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU",len(report["cases"]),"casos y dos capturas del mapa de trabajadores")


if __name__=="__main__":
    main()
