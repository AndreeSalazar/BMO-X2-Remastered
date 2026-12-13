"""Repetir el inventario Ryzen en QEMU. Leer cada DTE por direccion fisica."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.platform.dte_plan import DENIED, PER_PAGE, verify, layout
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.core.resources import process_seconds, source_lines
from tools.amd.ryzen_contract import REPORT, SITES, assemble, analyze
from tools.amd.ryzen_inventory import fixture, review


def controls(image, labels, inventory):
    rows = inventory["rows"]
    usb = next(i for i,n in enumerate(rows) if n["class"]=="0C0330")
    last = len(rows)-1
    def patch(key, pos, data):
        off = PAGE+labels[key]+pos
        require(image[off:off+len(data)]!=data, "control sin efecto")
        return image[:off]+data+image[off+len(data):]
    scope = PAGE+labels["special"]
    return {
        "ryzen": (image,"D"),
        "no_segments": (patch("efr",4,b"\x00"),"E"),
        "orphan": (patch("rows",8*usb+2,bytes([usb])),"G"),
        "alias": (patch("rows",8*15,struct.pack("<H",165)),"G"),
        "duplicate_rid": (patch("rows",8*last,struct.pack("<H",11011)),"G"),
        "no_irq": (patch("rows",8*usb+6,b"\0"),"I"),
        "shared_pin": (patch("gsi",1,b"\x20"),"I"),
        "low_gsi": (patch("gsi",3,b"\x17"),"I"),
        "duplicate_id": (patch("ids",1,b"\x0d"),"I"),
        "unknown_source": (patch("special",13,b"\xa1"),"I"),
        "permuted": (patch("special",0,image[scope+8:scope+24]+image[scope:scope+8]),"D"),
        "over_budget": (patch("rows",8*last,struct.pack("<H",0x2c00)),"M"),
    }


def expected(inventory, base, status):
    if status!="D":
        return bytes(36*PAGE), {}
    plan = layout(inventory["represented"],8)
    pages = plan["pages"]
    masks = [int(b["mask"],16) for b in inventory["branches"]]
    sources = [d["source"] for d in inventory["routes"]]
    pins = sum((b['apic_candidates']['offsets'] for b in inventory['branches']),[])
    bases = [base+(2+sum(pages[:i]))*PAGE for i in range(8)]
    return DENIED*(36*PER_PAGE), dict(masks=masks,pins=pins,sources=sources,bases=bases,pages=pages)


def capture(m, case, proc, labels, inventory, status):
    m.command("stop")
    regs = m.command("human-monitor-command", **{"command-line":"info registers"})
    def register(name):
        return int(re.search(name+r"=([0-9a-fA-F]+)",regs)[1],16)
    base = register("RBP")
    debug = (case/"debug.log").read_text("ascii")
    require("HLT=1" in regs and "CPL=0" in regs and register("RIP")==H+labels["stop.halt"]+1
            and register("RSP")==H+2*PAGE and not register("RFL")&0x600 and debug==status
            and PAGE*256<=base<=128*1024*1024-38*PAGE and base%PAGE==0, "parada "+case.name)
    m.command("pmemsave",val=base,size=38*PAGE,filename="ram.bin")
    mem = (case/"ram.bin").read_bytes()
    require(len(mem)==38*PAGE and not any(mem[labels["state_end"]:2*PAGE]), "pila o reserva")
    gold, fields = expected(inventory,base,status)
    tables = mem[2*PAGE:]
    require(tables==gold, "DTE parcial o con permisos")
    if status=="D":
        for key, fmt in (("masks","2Q"),("pins","8B"),("sources","3H"),("pages","8B"),("bases","8Q")):
            got = list(struct.unpack_from("<"+fmt,mem,labels[key]))
            require(got==fields[key], "campo "+key)
        buffers = [mem[addr-base:addr-base+pages*PAGE] for addr,pages in zip(fields["bases"],fields["pages"])]
        verify(layout(inventory["represented"],8), buffers, inventory["represented"])
    return dict(debug=debug,base=base,fields=fields,dte_sha256=sha256(tables),cpu_seconds=process_seconds(proc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    inventory = review()
    blob = fixture(inventory)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    (ROOT/"build/host").mkdir(exist_ok=True,parents=True)
    folder = Path(tempfile.mkdtemp(prefix="ryzen-",dir=ROOT/"build/host"))
    image, labels, hashes = assemble(folder/"a",blob)
    require((image,labels,hashes)==assemble(folder/"b",blob), "ELF no reproducible")
    pin, sites = analyze(image,labels,hashes,blob)
    require(pin==manifest["ryzen_probe"] and sites.encode()==(ROOT/SITES).read_bytes(),"contrato Ryzen")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"], "cargador")
    require(run("nasm","-v").startswith("NASM version 3.02 "), "NASM")
    changes = [64+4,120+40,PAGE,PAGE+labels["stop"],PAGE+labels["snapshot"],PAGE+labels["pages"]]
    for pos in changes:
        other = bytearray(image)
        other[pos] ^= 1
        try:
            changed,_ = analyze(bytes(other),labels,hashes,blob)
        except ValueError:
            continue
        require(changed!=pin,"mutacion omitida")
    probes = controls(image,labels,inventory)
    head = dict(state="qemu",machine="Q35 TCG, BSP, 128 MiB, captura Ryzen",
                image_sha256=pin["sha256"],elf_bytes=len(image),critical_bytes=pin["bytes"],
                state_bytes=pin["state_bytes"],data_bytes=pin["data_bytes"],dte_bytes=36*PAGE,
                permissions=[],mutations=len(changes),cpu_w=None,cpu_c=None)
    if args.review:
        report = json.loads((ROOT/REPORT).read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(probes),
                "resumen de la sonda Ryzen")
    else:
        report = dict(**head,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
        print(folder,flush=True)
    for name,(elf,status) in probes.items():
        if not args.review:
            case = folder/name
            def observe(m,c,p):
                return capture(m,c,p,labels,inventory,status)
            row = boot(case,elf,observe,True)
            writes = (case/"trace").read_text().count("amdvi_mmio_write")
            report["cases"][name] = dict(**row,image_sha256=sha256(elf),amdvi_mmio_writes=writes)
            print(name,row["debug"],flush=True)
        row = report["cases"][name]
        base = row["base"]
        gold,fields = expected(inventory,base,status)
        require(PAGE*256<=base<=128*1024*1024-38*PAGE and base%PAGE==0 and
                row["debug"]==status and row["fields"]==fields and row["dte_sha256"]==sha256(gold)
                and row["image_sha256"]==sha256(elf) and row["amdvi_mmio_writes"]==0,"evidencia "+name)
    if not args.review:
        target = ROOT/REPORT if args.record else folder/"ryzen.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU Ryzen",len(probes),"casos, 4608 DTE, cero concesiones")


if __name__=="__main__":
    main()
