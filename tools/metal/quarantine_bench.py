"""Q35 desechable. Prueba de cierre y reset del grupo entero. Nunca empaquetar."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from tools.input.input_bench import boot
from tools.metal.metal_bench import observe
from tools.metal.metal_cases import variants
from tools.metal.metal_contract import analyze, assemble, EFI
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256
from tools.core.resources import source_lines
from tools.metal.usb_b_controls import group

REPORT = ROOT/"Reports/quarantine.json"
SCREEN = REPORT.with_suffix(".png")
PREFIX = "usb_b_fence"
# Mismo recuento con otra funcion, extremo de la ranura y grupo minimo.
OTHER_GROUPS = {PREFIX+"_replace_one":[0,2,3,4], PREFIX+"_replace_four":[0,1,2,3],
                PREFIX+"_last":[0,1,3,4,7], PREFIX+"_minimal":[0,3]}
PORT = "pcie-root-port 00:05.0"
ORDER = [PORT,"pci-testdev 01:00.0","pci-testdev 01:00.1","qemu-xhci 01:00.3","pci-testdev 01:00.4"]
CLOSE = ["pci_cfg_write "+name+" @0x4 <- 0x400" for name in ORDER]
RESET = ["pci_cfg_write "+PORT+" @0x3e <- 0x40","usb_xhci_reset === RESET ===",
         "pci_cfg_write "+PORT+" @0x3e <- 0x0"]


def metal(manifest):
    # Es una lectura visual del ELF anterior, sin atestacion del arranque.
    d = json.loads((ROOT/"Reports/metal-e007276.json").read_bytes())
    v = d["observed"]
    require(d["profile"]=="usb_b" and d["state"]=="metal" and d["commit"].startswith("e007276")
            and sha256((ROOT/"Reports"/d["photo"]).read_bytes())==d["photo_sha256"]
            and d["files_checked_after_boot"]["entry.elf"]==manifest["usb_b"]["sha256"]
            and not d["permissions"] and not d["frozen"],"foto del propietario")
    def pair(key):
        return [int(x,16) for x in v[key]]
    mapping,flr = pair("members_flr")
    masters,gaps = pair("bme_acs")
    require(v["stage"]==[9,1] and v["rid"][1]==0x2b03 and v["buses"][1]=="2B2B"
            and pair("pending_unknown")==[0,0] and pair("pages_denied")==[36,4608]
            and mapping==gaps==0x11b and flr==0x1b and masters==0x108 and v["acs"][1]=="00000003"
            and v["members"][1]==mapping.bit_count() and v["bme"][1]==masters.bit_count()
            and v["acs_gaps"][1]==gaps.bit_count(),"mascaras del Ryzen")
    inventory = json.loads((ROOT/"Reports/ryzen-host.json").read_bytes())
    branches = inventory["branches"]
    controllers = [d for d in inventory["rows"] if d["class"].upper()=="0C0330"]
    require(len(controllers)==len(branches)==2 and v["members"]==[len(b["members"]) for b in branches]
            and all(not b["private"] and not b["acs_verified"] for b in branches),"revisar topologia")
    members = branches[1]["members"]
    def expand(mask):
        return [rid for rid in members if mask & (1<<(8 if rid==65 else rid&7))]
    require(expand(masters)==[65,11011] and expand(gaps)==[65,11008,11009,11011,11012],"grupo")
    return dict(group=members,inherited=expand(masters),acs_incomplete=expand(gaps),
                flr_advertised=expand(flr),isolated=False,reset_allowed=False,permissions=[])


def probes(image, labels):
    base = variants(image,labels)
    cases = {k:base[k] for k in ("no_fb","no_ivrs","bad_pin","guard")}
    cases.update({PREFIX:(image,"9"), PREFIX+"_extra":(image,"7"), PREFIX+"_missing":(image,"7"),
                  PREFIX+"_unmarked":(image,"5"), PREFIX+"_bad_index":base["bad_index"]})
    cases.update(dict.fromkeys(OTHER_GROUPS,(image,"7")))
    # Sustituir unicamente la condicion esperada o la fuente de una lectura.
    # Sin alterar destinos, escrituras, limites de recorrido ni habilitar DMA.
    def patch(name,label,delta,old,new,status):
        pos = labels[label]-6*PAGE+delta
        require(image[pos]==old and old!=new,"control "+label)
        cases[PREFIX+"_"+name] = (image[:pos]+bytes([new])+image[pos+1:],status)
    patch("identity","quarantine.identity",7,16,17,"7")
    patch("budget","quarantine.budget",6,0,1,"7")
    patch("locked","quarantine.locked",2,0,1,"8")
    patch("receipt","recover_group.receipt",3,64,65,"8")
    patch("bar","quarantine.bar",4,4,5,"8")
    patch("final","recover_group.finish",6,1,2,"8")
    # Leer el conjunto presente como si hubiera transacciones pendientes.
    pos = labels["quarantine.pending"]-6*PAGE+2
    delta = labels["seen_mask"]-labels["pending_mask"]
    disp, = struct.unpack_from("<i",image,pos)
    require(labels["quarantine.pending"]+7+disp==labels["pending_mask"],"origen")
    cases[PREFIX+"_pending"] = (image[:pos]+struct.pack("<i",disp+delta)+image[pos+4:],"7")
    return cases


def snapshot(m,case,proc,image,labels,status):
    result = observe(m,case,proc,image,labels,status)
    if case.name.startswith(PREFIX):
        result["children"] = group(m)
        configs = []
        for rid in [40]+[256+n for n in result["children"]]:
            m.command("pmemsave",val=0xe0000000+PAGE*rid,size=64,filename="ecam.bin")
            raw = (case/"ecam.bin").read_bytes()
            if rid==259:
                result["bar0"], = struct.unpack_from("<Q",raw,16)
            configs.append([rid,*struct.unpack_from("<IH",raw),struct.unpack_from("<H",raw,62)[0]])
        result["ecam"] = configs
    return result


def check(name,row,image,status):
    require(row["debug"]==status and row["sha256"]==sha256(image),"estado "+name)
    if not name.startswith(PREFIX):
        return
    functions = [0,1,3]
    if name!=PREFIX+"_missing":
        functions.append(4)
    if name==PREFIX+"_extra":
        functions.append(5)
    functions = OTHER_GROUPS.get(name,functions)
    require(row["children"]==functions,"topologia")
    command = [7]*7
    ops = []
    reset = int(name in (PREFIX,PREFIX+"_receipt",PREFIX+"_bar",PREFIX+"_final"))
    if name==PREFIX+"_locked":
        command[0] = 0x400
        ops = CLOSE[:1]
    if reset:
        command = [0x400,0,0,0,0]
        ops = CLOSE+RESET
        if name==PREFIX+"_bar":
            command[1:3] = [0x400,0x400]
            ops += CLOSE[1:3]
        elif name!=PREFIX+"_receipt":
            command = [0x400]*5
            ops += CLOSE[1:]
    require((row["bar0"]==4 if reset else row["bar0"]>4),"BAR0 de xHCI")
    expected = [[40,0xc1b36,command[0],0]]
    for index,fn in enumerate(functions,1):
        expected.append([256+fn,0xd1b36 if fn==3 else 0x51b36,command[index],0])
    require(row["ecam"]==expected,"configuracion final "+name+str(row["ecam"]))
    require(row["writes"]==ops and row["amdvi_writes"]==row["translations"]==0,"traza "+name)
    v = row["values"]
    require(v[:2]==[int(status),0] and v[-2:]==[0x11b if status=="9" else 0,reset],"sello")
    if status=="9":
        require(v[8:12]==[5,5,259,0xa01] and v[30:36]==[0x11b,0x11b,0,0x13,0x11b,0],"grupo")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    folder = Path(tempfile.mkdtemp(prefix="quarantine-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,labels,deps = assemble(folder/"first",True,True)
    require((image,labels,deps)==assemble(folder/"again",True,True),"reproduccion")
    pin,sites = analyze(image,labels,deps,True,True)
    require(pin==manifest["quarantine"] and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/EFI).read_bytes())==manifest["bootloader"]["efi_sha256"],"EFI")
    cases = probes(image,labels)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"falta control")
    # Mutar la tercera carga, el filtro de CPU y el codigo de cierre y reset.
    offsets = [176+4,PAGE+labels["devices"]+8,3*PAGE,labels["quarantine.close"]-6*PAGE,
               labels["recover_group"]-6*PAGE,labels["recover_group.assert_reset"]-6*PAGE+4]
    for pos in offsets:
        changed = bytearray(image)
        changed[pos] ^= 1
        try:
            other,_ = analyze(bytes(changed),labels,deps,True,True)
        except ValueError:
            continue
        require(other!=pin,"imagen alterada")
    head = dict(state="qemu",profile="quarantine",metal_observation=metal(manifest),permissions=[],
                elf_bytes=len(image),mutations=len(offsets),cpu_w=None,cpu_c=None,
                **{k:pin[k] for k in ("bytes","critical_bytes","state_bytes","data_bytes","sha256")})
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases)
                and sha256(SCREEN.read_bytes())==report["cases"][PREFIX]["screen_sha256"],"informe")
    else:
        report = dict(**head,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    require(report["nasm"].startswith("NASM version 3.02 "),"version NASM")
    for name,(elf,status) in cases.items():
        if not args.review:
            case = folder/name
            def sample(m,c,p):
                return snapshot(m,c,p,elf,labels,status)
            row = boot(case,elf,sample,True)
            if name.startswith(PREFIX):
                trace = (case/"trace").read_text()
                marker = "amdvi_mmio_read AMDVI_MMIO_CONTROL read addr 0x18, size 8"
                if status!="5":
                    require(trace.count(marker)==1,"frontera del inventario")
                else:
                    require(marker not in trace,"lectura AMD-Vi sin marca")
                    marker = "amdvi_mmio_read AMDVI_MMIO_CONTROL read addr 0x18, size 4"
                    require(marker in trace,"frontera del firmware")
                tail = trace.split(marker)[-1].splitlines()
                row.update(writes=[line for line in tail if line.startswith(("pci_cfg_write","usb_xhci_reset"))],
                           amdvi_writes=trace.count("amdvi_mmio_write"),
                           translations=trace.count("amdvi_translation_result"))
            row["sha256"] = sha256(elf)
            report["cases"][name] = row
            print(name,row["debug"],flush=True)
        check(name,report["cases"][name],elf,status)
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        if args.record:
            shutil.copyfile(folder/PREFIX/"screen.png",SCREEN)
        # Una fila de enteros o una funcion ECAM por linea.
        body = re.sub(r"\[[\d,\s]+\]",lambda m:json.dumps(json.loads(m[0])),json.dumps(report,indent=2))
        require(json.loads(body)==report,"serializacion")
        target.write_text(body+"\n","ascii",newline="\n")
    print("GREEN QEMU",len(cases),"casos de cuarentena, cero concesiones")


if __name__=="__main__":
    main()
