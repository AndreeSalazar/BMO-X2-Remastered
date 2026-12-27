"""Doble lectura INTx en Q35. Sin conceder DMA ni programar la ruta."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from tools.input.input_bench import boot
from tools.input.input_inventory import configure
from tools.metal import metal_bench as base
from tools.metal.metal_contract import assemble, analyze
from tools.platform.platform_contract import H, PAGE, ROOT, require, run, sha256

REPORT = ROOT/"Reports/gsi18.json"
SCREEN = REPORT.with_suffix(".png")
PIN = "3d2ae7376979637cea635af6298648c4b2a921f964e56bc68ac534062e97ea24"


def build(folder):
    image,l,h = assemble(folder/"a",gsi=True)
    require((image,l,h)==assemble(folder/"b",gsi=True),"reconstruccion 18")
    pin,sites = analyze(image,l,h)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["gsi18"] and pin["sha256"]==PIN and pin["critical_bytes"]<=4096
            and pin["data_bytes"]<=57344 and (ROOT/pin["sites"]).read_bytes()==sites.encode()
            and run("nasm","-v").startswith("NASM version 3.02 "),"contrato 18")
    require(sha256((ROOT/base.EFI).read_bytes())==manifest["bootloader"]["efi_sha256"],"EFI")
    changes = [68,160]+[PAGE+l[k] for k in (*pin["modules"],"map_page","gdtr","zen_tables","candidates",
                                           "read_routes.select","read_routes.device","read_routes.masked")]
    for pos in changes:
        other = bytearray(image)
        other[pos] ^= 1
        try:
            altered,_ = analyze(bytes(other),l,h)
        except ValueError:
            continue
        require(altered!=pin,"mutacion aceptada")
    # La instruccion de seleccion tampoco puede apuntar a IOWIN.
    pos = PAGE+l["read_routes.select"]
    require(image[pos:pos+2]==b"\x89\x0b","selector")
    try:
        analyze(image[:pos]+b"\x89\x4b\x10\x8b\x4b\x10"+image[pos+6:],l,h)
    except ValueError as exc:
        require("escritura" in str(exc),"rechazo ajeno al destino")
    else:
        raise ValueError("IOWIN aceptada")
    return image,l,dict(state="qemu",profile="gsi18",permissions=[],delivery_verified=False,
                        physical_boot_verified=False,critical_bytes=pin["critical_bytes"],
                        data_bytes=pin["data_bytes"],mutations=len(changes)+1,
                        files={"EFI/BOOT/BOOTX64.EFI":manifest["bootloader"]["efi_sha256"],
                               "limine.conf":h[base.CONFIG],"entry.elf":PIN})


def variants(image,l):
    cases = base.variants(image,l)
    # Solo en la copia virtual. Cambiar las comparaciones, nunca los permisos.
    for key,label,offset,old,new in (
            ("changed_pin","pin",3,0x3d,0x3c),
            ("changed_index","q35",32,0x24,0x2e),
            ("changed_low","low",3,0xf8,0xfc),
            ("changed_high","high",2,0xfc,0xf8),
            ("unmasked","masked",-2,1,0)):
        p = PAGE+l["read_routes."+label]+offset
        require(image[p]==old,"control "+key)
        cases[key] = (image[:p]+bytes([new])+image[p+1:],"7")
    return cases


def config(args,key,bridge):
    return configure(args,key,True)+["-trace","enable=pci_cfg_write","-d","exec,nochain","-dfilter",f"{H:#x}+1"]


def exercise(case,image,l,status,**kwargs):
    def sample(m,c,p):
        return base.observe(m,c,p,image,l,status)
    row = boot(case,image,sample,configure_machine=config,**kwargs)
    row.pop("cpu_seconds")
    trace = (case/"trace").read_text()
    marker = f"/{H:x}/"
    require(trace.count(marker)==1 and "pci_cfg_write" in trace.split(marker)[0],"marca PCI")
    row.update(sha256=sha256(image),amdvi_writes=trace.count("amdvi_mmio_write"),
               pci_writes_after_entry=trace.split(marker)[1].count("pci_cfg_write"),
               efr_read="AMDVI_MMIO_EXT_FEATURES read addr 0x30, size 8" in trace)
    return row


def verify(name,row,status,image,normal):
    require(row["pci_writes_after_entry"]==0,"escritura PCI")
    sampled = status=="7" and name!="bad_index"
    if sampled:
        require(row["values"]==[7]+normal["values"][1:],"rechazo tras primera muestra")
    base.verify(name,row,status,image,sampled=sampled)


def review(folder,run_cases=False,record=False):
    image,l,head = build(folder)
    cases = variants(image,l)
    report = dict(**head,cases={}) if run_cases else json.loads(REPORT.read_bytes())
    rows = report["cases"]
    for name,(elf,status) in cases.items():
        if run_cases:
            rows[name] = exercise(folder/name,elf,l,status,bridge=True)
            print(name,rows[name]["debug"],flush=True)
        verify(name,rows[name],status,elf,rows["normal"])
    require(report==dict(**head,cases=rows) and set(rows)==set(cases),"informe 18")
    screen = folder/"normal/screen.png" if run_cases else SCREEN
    require(sha256(screen.read_bytes())==rows["normal"]["screen_sha256"],"captura 18")
    if run_cases:
        esp = folder/"normal/esp"
        require({p.relative_to(esp).as_posix():sha256(p.read_bytes())
                 for p in esp.rglob("*") if p.is_file()}==head["files"],"ESP 18")
        if record:
            shutil.copyfile(screen,SCREEN)
        (REPORT if record else folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("Q35",len(cases),"casos, GSI 10 virtual. Sin entrega.")
    return image,l,rows["normal"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="gsi18-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    review(folder,not args.review,args.record)


if __name__=="__main__":
    main()
