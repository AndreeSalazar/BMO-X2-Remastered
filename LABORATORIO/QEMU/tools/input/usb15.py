"""Sonda 15. Una retirada y dos inventarios de B. Solo Q35 virtual."""
import argparse
import json
import re
import struct
import tempfile
from copy import deepcopy
from pathlib import Path

from tools.amd.parked_bench import machine
from tools.amd.retirement import sites
from tools.core import core_guard, core_lock, core_retire
from tools.core.qmp import registers
from tools.input import usb11
from tools.input.branch15_contract import mutations
from tools.input.input_bench import boot, verify_rejection, verify_trace
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, LLVM, require, run, sha256

REPORT = ROOT/"Reports/usb15.json"
DENY = {"missing":"KB!", "unexpected":"KB!", "other_model":"KB!", "no_port":"KB!", "short":"KA!"}
MEMBERS = (0x30,0x100,0x101,0x103,0x104)
LAYOUT = core_guard.USB15


def build(folder, manifest, profile="usb15", layout=LAYOUT):
    require(profile in ("usb15","usb16"),"perfil de inventario")
    core_lock.check_manifest(manifest)
    pin = manifest[profile]
    for name in ("first","second"):
        dest = folder/name
        dest.mkdir()
        image, clients, labels = assemble(dest,probe15=profile=="usb15",probe16=profile=="usb16")
        deps = dependencies(dest)
        contract, listing = analyze(image,clients,labels,deps)
        require(contract==pin and listing==(ROOT/pin["sites"]).read_bytes(),"contrato "+profile)
    require(pin["clients"]==manifest["usb13"]["clients"]==manifest["input_pair"]["clients"]
            and pin["critical_bytes"]==layout.critical_bytes and pin["bytes"]==layout.critical_bytes+layout.aux_bytes<=8192
            and pin["data_bytes"]==57344,"coste o clientes")
    controls = mutations(image,pin["modules"])
    require(set(controls)=={m["negative"] for m in pin["modules"].values()},"negativos")
    for key, bad in controls.items():
        try:
            core_lock.check_image(profile,bad)
        except ValueError:
            continue
        raise ValueError("candado "+key)
    files = {"limine.conf":deps["kernel/boot/limine.conf"],"entry.elf":sha256(image),
             "EFI/BOOT/BOOTX64.EFI":manifest["bootloader"]["efi_sha256"]}
    return image, labels, files, sorted(controls)


def config(args, key, bridge, points):
    args = machine(args,key,False)
    if key!="no_port":
        args += ["-device","pcie-root-port,id=portB,slot=6,addr=06.0"]
        for fn in (0,1,3,4,7):
            if (fn==4 and key=="missing") or (fn==7 and key!="unexpected"):
                continue
            model = "qemu-xhci,msi=off,msix=off" if fn==3 and key!="other_model" else "pci-testdev"
            device = f"{model},id=b{fn},bus=portB,addr=00.{fn}"
            args += ["-device",device+(",multifunction=on" if not fn else "")]
    return args+["-trace","enable=pci_cfg_read","-trace","enable=pci_cfg_write","-d","exec,nochain",
                 "-dfilter",",".join(f"{H+x:#x}+1" for x in points)]


def member(page):
    # El anfitrion coteja ECAM sin entregar la ventana a ningun cliente.
    def word(off):
        return struct.unpack_from("<H",page,off)[0]
    def dword(off):
        return struct.unpack_from("<I",page,off)[0]
    require(len(page)==PAGE,"lectura ECAM corta")
    info = dict(model=hex(dword(0)),class_code=hex(dword(8)>>8),command=word(4),
                intx=word(60),pending=None,flr=None,acs=None,sha256=sha256(page))
    if word(6)&16:
        pos = page[52]
        seen = set()
        while pos:
            require(64<=pos<=252 and not pos%4 and pos not in seen,"cadena PCI")
            seen.add(pos)
            if page[pos]==16:
                require(pos<=244 and info["flr"] is None,"capacidad PCIe")
                info.update(pending=bool(word(pos+10)&32),flr=bool(dword(pos+4)&(1<<28)))
            pos = page[pos+1]
    if info["flr"] is not None:
        pos = 256
        while pos:
            require(256<=pos<=4092 and not pos%4 and pos not in seen,"cadena extendida")
            seen.add(pos)
            if word(pos)==13:
                require(pos<=4088 and info["acs"] is None,"ACS truncado o repetido")
                info["acs"] = [word(pos+4),word(pos+6)]
            pos = dword(pos)>>20
    return info


def snapshot(m,case,phase,labels,layout=LAYOUT):
    sample = core_retire.snapshot(m,case,phase,labels,layout)
    data = (case/phase/"page-1.bin").read_bytes()
    fields = struct.unpack_from("<6I",data,labels["branch_records"]-PAGE)
    sample.update(records=list(fields[:5]),passes=fields[5],branch={})
    for rid in MEMBERS:
        name = f"{phase}/rid-{rid}.bin"
        m.command("pmemsave",val=0xe0000000+rid*PAGE,size=PAGE,filename=name)
        sample["branch"][hex(rid)] = member((case/name).read_bytes())
    return sample


def executed(trace):
    # TCG puede anunciar un bloque y detenerse antes de ejecutarlo.
    # Solo descartar el anuncio si coinciden bloque, PC y reintento inmediato.
    return re.sub(r"^(Trace \d+: ([0-9a-f]+) \[\w+/([0-9a-f]+)/[^\n]*\n)"
                  r"Stopped execution of TB chain before \2 \[\3\] *\n(?=\1)",
                  "",trace,flags=re.M)


def scan(trace, start, stop):
    # Limitar la ventana a la ejecucion NASM. QMP lee ECAM fuera de ella.
    body = trace.split(f"/{H+start:x}/")[1].split(stop)[0]
    entries = re.findall(r"^pci_cfg_read \S+ (00:06\.0|01:\w\w\.\d) @0x0 -> (0x\w+)$",body,re.M)
    expected = [("00:06.0","0xc1b36")]
    for index in range(256):
        model = 0xd1b36 if index==3 else 0x51b36 if index in (0,1,4) else 0xffffffff
        expected.append((f"01:{index//8:02x}.{index%8}",hex(model)))
    require(entries==expected,"barrido incompleto")
    return len(entries)


def trial(folder,image,labels,files,key):
    points = {0:"start"}
    if key not in DENY:
        for name in ("branch15","remote_ap","remote_ap.flush","remote_ap.ack","remote_close.seal",
                     "retire_driver","channel_close","dma_reopen","reset_only","terminal"):
            points[labels[name]] = name
        points[sites(image,labels)[3]] = "terminal_reload"

    def capture(m,case,proc):
        if key in DENY:
            marker = (case/"debug.log").read_text("ascii")
            regs = registers(m,0)
            require(marker==DENY[key] and "HLT=1" in regs and "CPL=0" in regs,key+" "+marker)
            return marker
        def inspect(m,case,phase,l):
            sample = snapshot(m,case,phase,l)
            core_guard.verify_sample(sample,image,phase=="after",LAYOUT)
            return sample
        return core_retire.capture_retirement(m,case,labels,inspect,"KZ")

    case = folder/key
    print(key,flush=True)
    result = boot(case,image,capture,configure_machine=lambda *a:config(*a,points))
    esp = case/"esp"
    require({p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}
            ==files,"otra ESP")
    trace = executed((case/"trace").read_text("ascii"))
    writes = usb11.commands(trace)
    if key in DENY:
        verify_rejection(trace)
        require(not writes,"escritura durante rechazo")
        return dict(debug=result,pci_writes=writes,amdvi_writes=0)
    require(writes==[("00:05.0",v) for v in (0x402,6,0x400)],"escritura fuera del xHCI directo")
    result["events"] = core_retire.trace_events(trace,points)
    result["scans"] = [scan(trace,labels["branch15"],"pci_cfg_write"),
                       scan(trace,labels["reset_only"],f'/{H+labels["terminal"]:x}/')]
    base = result["before"]["root"]-5*PAGE
    dma = dict(hardware={"bdf":"00:05.0"},completion=dict(address=hex(base+PAGE+504),
               observed=result["after"]["receipt"],stopped_at=0),frames=[base+18*PAGE])
    verify_trace(case,"reader_stop",dma)
    result["dma"] = dma
    return result


def verify_branch(sample):
    rows = sample["branch"]
    require(set(rows)==set(map(hex,MEMBERS)),"miembros de B")
    for rid,record in zip(MEMBERS,sample["records"],strict=True):
        row = rows[hex(rid)]
        port, usb = rid==48, rid==259
        model, code = ((0xc1b36,0x60400) if port else (0xd1b36,0xc0330) if usb else (0x51b36,0xff00))
        require(row["model"]==hex(model) and row["class_code"]==hex(code) and
                row["command"]==7 and row["intx"]==(0x10b if port or usb else 255)
                and record==row["command"] | row["intx"]<<16,"PCI de B")
        require(row["acs"]==([95,0] if port else None) and
                row["pending"] is (False if port or usb else None) and
                row["flr"] is (False if port or usb else None),"ACS o estado PCIe")


def verify(result,image,reader):
    core_lock.check_image("usb15",image)
    require(reader["bytes"]==1032 and reader["sha256"]==sha256(image[10*PAGE:10*PAGE+1032]),"lector")
    before, after = result["before"], result["after"]
    for phase,retired in ((before,False),(after,True)):
        core_guard.verify_sample(phase,image,retired,LAYOUT)
        verify_branch(phase)
        require(phase["reader_sha256"]==reader["sha256"] and phase["journal"]==[0,2**64-1,0x10003],
                "lector o diario alterado")
        require(phase["ready"]==4095 and phase["done"]==(8191 if retired else 0)
                and phase["root"]==before["root"]==phase["control"][0]["CR3"],"barrera o raiz")
        expected = ("KZ",2,1,64,0,2) if retired else ("K",1,0,32,0x90,1)
        require(tuple(phase[k] for k in ("debug","generation","closed","receipt","device_status","passes"))
                ==expected,"fase de retirada")
    require(before["grants"]==dict(zip(core_retire.HANDLES,(0x10003,0x10004,0x10005,0x10006,0)))
            and after["grants"]==dict.fromkeys(core_retire.HANDLES,0),"permisos")
    require(before["branch"]==after["branch"] and result["scans"]==[257,257],"cambio en B")
    events = result["events"]
    require(events[1]==["branch15",0] and events[43:]==[["reset_only",0],["terminal",0],
            ["terminal_reload",0]],"orden del inventario")
    core_retire.verify_barrier(events[:1]+events[2:43])
    base = before["root"]-5*PAGE
    require(result["dma"]==dict(hardware={"bdf":"00:05.0"},invalidations=1,rejected_dma=[],
            completion=dict(address=hex(base+PAGE+504),observed=64,stopped_at=0),
            frames=[base+18*PAGE]),"DMA ajeno o residual")


def negatives(result,image,reader):
    rejected = []
    for key, path, value in (
            ("lost_ack",("after","done"),0x17ff),("early_seal",("events",41),["remote_close.seal",0]),
            ("changed_command",("after","branch","0x103","command"),3),
            ("missing_scan",("after","passes"),1),("early_scan",("events",42),["reset_only",0]),
            ("changed_reader",("before","reader_sha256"),"0"*64),
            ("alias",("after","tables","11","6"),"0x5"),("dma",("after","tables","17","1"),"0x1"),
            ("no_wp",("before","control",11,"CR0"),0),("grant",("after","grants","tx"),0x10004)):
        bad = deepcopy(result)
        obj = bad
        for k in path[:-1]:
            obj = obj[k]
        obj[path[-1]] = value
        try:
            verify(bad,image,reader)
        except ValueError:
            rejected.append(key)
            continue
        raise ValueError("control aceptado "+key)
    return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="usb15-",dir=host))
    print(folder,flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image, labels, files, controls = build(folder,manifest)
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        result, denied = saved["run"],saved["denied"]
    else:
        result = trial(folder,image,labels,files,"retire")
    pin = manifest["usb15"]
    reader = pin["clients"]["reader"]
    verify(result,image,reader)
    if not args.review:
        denied = {k:trial(folder,image,labels,files,k) for k in DENY}
    require(denied=={k:dict(debug=v,pci_writes=[],amdvi_writes=0) for k,v in DENY.items()},"rechazos")
    report = dict(profile="usb15",state="qemu",metal=False,frozen=False,permissions_metal=[],
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  files=files,clients=pin["clients"],code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],run=result,denied=denied,controls=controls,
                  rejected=negatives(result,image,reader))
    if args.review:
        require(report==saved,"informe usb15")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("usb15 Q35, 12 acuses, dos barridos de B, cinco rechazos, lector intacto")


if __name__ == "__main__":
    main()
