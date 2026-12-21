"""Sonda 14. Leer AMD-Vi y repetir inventario USB B sin conceder acceso."""
import argparse
import json
import shutil
import struct
import tempfile
from pathlib import Path

from tools.input.input_bench import boot
from tools.metal import usb_b_bench as prior
from tools.metal.metal_contract import assemble, analyze
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

REPORT = ROOT/"Reports/usb14.json"
SCREEN = ROOT/"Reports/usb14.png"


def decode(efr,control):
    require(all(type(v) is int and 0<=v<2**64 for v in (efr,control)),"registro")
    maximum = 1 << ((efr>>38)&3)
    configured = 1 << ((control>>34)&7)
    require(configured<=maximum,"configuracion no soportada")
    return maximum,configured,control&1


def variants(image,l):
    cases = prior.probes(image,l)
    # Invertir una rama en cada copia de control, sin escrituras a MMIO.
    for name,delta,opcode in (("efr",7,0x85),("ctrl",7,0x85),("valid",2,0x87),
                              ("again",3,0x85),("match",3,0x85),("command",4,0x85),
                              ("absent",4,0x85)):
        pc = l["segment14."+name]-42*PAGE+delta
        require(image[pc:pc+2]==bytes([15,opcode]),"salto "+name)
        cases["usb_b_"+name] = (image[:pc+1]+bytes([opcode^1])+image[pc+2:],"8")
    # Solo en copias de laboratorio. Usar las ocho bases privadas en
    # lugar de leer registros de segmentos inexistentes en Q35.
    start = l["segment14"]
    at = start-42*PAGE
    require(image[at+25:at+33]==bytes.fromhex("488b4330488b5318") and
            image[at+145:at+148]==bytes.fromhex("4889d8") and
            image[at+173:at+181]==bytes.fromhex("488d84cb00010000"),"sitios del modelo")
    for name,field,status in (("eight",3,"9"),("disabled",0,"9"),("reserved",4,"8")):
        data = bytearray(image)
        data[at+25:at+59] = (bytes.fromhex("48b8")+struct.pack("<Q",3<<38)+
            bytes.fromhex("48ba")+struct.pack("<Q",(field<<34)|int(field==3))+
            bytes.fromhex("4c8d1d")+struct.pack("<i",l["segment_pa"]-start-52)+bytes([144])*7)
        data[at+145:at+148] = bytes.fromhex("4c89d8")
        data[at+173:at+181] = bytes.fromhex("498d84cb08000000")
        cases["usb_b_"+name] = (bytes(data),status)
    return cases


def run_case(folder,name,elf,l,status,plan,rids,offsets):
    case = folder/name
    def sample(m,c,p):
        return prior.capture(m,c,p,elf,l,status,plan,rids,offsets)
    row = boot(case,elf,sample,True)
    trace = (case/"trace").read_text()
    print(name,row["debug"],row.get("values",[])[6:8],flush=True)
    return dict(**row,sha256=sha256(elf),amdvi_writes=trace.count("amdvi_mmio_write"),
                translations=trace.count("amdvi_translation_result"))


def validate(name,row,elf,status,plan,offsets):
    if status!="8":
        prior.validate(name,row,elf,status,plan,offsets)
    else:
        require(row["debug"]=="8" and row["sha256"]==sha256(elf) and row["values"][:2]==[8,0]
                and not row["amdvi_writes"] and not row["translations"]
                and row["pool_sha256"]==sha256(prior.DENIED*4608)
                and row["functions"]==[0,1,3,4],"rechazo 14")
    if status=="9":
        values = row["values"]
        maximum,configured,enabled = decode(*struct.unpack("<QQ",struct.pack("<4I",*values[2:6])))
        if name in ("usb_b_eight","usb_b_disabled"):
            maximum,configured,enabled = decode(3<<38,(3<<34)|1 if name=="usb_b_eight" else 0)
        bases = (1<<configured)-1 if maximum==8 else 0
        require(values[6:8]==[maximum,configured] and values[22:24]==[enabled,bases]
                and values[28:30]==[0x11b,0x11b],"campos de la 14")


def build(folder):
    from tools.amd.retire_media import SEGMENT_PIN
    pin = json.loads((ROOT/"kernel/manifest.json").read_bytes())["usb14"]
    for name in ("first","second"):
        image,l,h = assemble(folder/name,True,segment=True)
        actual,sites = analyze(image,l,h,True)
        require(pin==actual and sha256(image)==SEGMENT_PIN and
                (ROOT/pin["sites"]).read_bytes()==sites.encode(),"contrato 14")
    require(pin["bytes"]<=8192 and pin["critical_bytes"]<=4096 and pin["data_bytes"]==44*PAGE
            and all(m["negative"] in variants(image,l) for m in pin["modules"].values()),"cuota o negativos")
    # Mutaciones sin ejecutar. Incluir lecturas, desplazamientos, salto de
    # limite y destinos enlazados en el nuevo modulo auxiliar.
    positions = [l["segment14"]-42*PAGE+n for n in
                 (0,20,25,29,62,65,95,98,135,137,148,151,173)]
    positions.extend(l["segment14."+k]-42*PAGE for k in ("read","match","command","absent","child"))
    for pos in positions:
        bad = bytearray(image)
        bad[pos] ^= 1
        try:
            changed,_ = analyze(bytes(bad),l,h,True)
        except ValueError:
            continue
        require(changed!=pin,"mutacion aceptada")
    return image,l


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--review-run",type=Path)
    args = parser.parse_args()
    require(not (args.review and args.review_run),"modos")
    folder = Path(tempfile.mkdtemp(prefix="usb14-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l = build(folder)
    rids,plan,offsets = prior.evidence()
    tests = variants(image,l)
    pin = json.loads((ROOT/"kernel/manifest.json").read_bytes())["usb14"]
    head = dict(profile="usb14",state="qemu",physical_boot_verified=False,
                permissions=[],segments_programmed=False,exclusive=False,
                sha256=sha256(image),code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                data_bytes=pin["data_bytes"],mutations=18)
    source = args.review_run or folder
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(set(report)==set(head)|{"cases"} and all(report[k]==v for k,v in head.items()),"cabecera")
        rows = report["cases"]
    elif args.review_run:
        rows = json.loads((source/"rows.json").read_bytes())
    else:
        rows = {k:run_case(folder,k,blob,l,status,plan,rids,offsets)
                for k,(blob,status) in tests.items()}
        (folder/"rows.json").write_text(json.dumps(rows),"ascii")
    require(set(rows)==set(tests),"casos")
    for name,(blob,status) in tests.items():
        row = rows[name]
        validate(name,row,blob,status,plan,offsets)
        if not args.review:
            case = source/name
            require((case/"esp/entry.elf").read_bytes()==blob and (case/"debug.log").read_text()==status,
                    "ELF o fase incorrectos")
            trace = (case/"trace").read_text()
            require((not trace if name=="no_ivrs" else "amdvi_iotlb_reset" in trace) and "amdvi_mmio_write" not in trace and
                    "amdvi_translation_result" not in trace,"actividad AMD-Vi")
            if status!="F":
                mem = (case/"ram.bin").read_bytes()
                require(list(struct.unpack_from("<38I",mem,l["results"]))==row["values"] and
                        sha256(mem[9*PAGE:45*PAGE])==row["pool_sha256"] and
                        sha256((case/"screen.png").read_bytes())==row["screen_sha256"],"muestra distinta")
    if not args.review:
        if args.record:
            shutil.copyfile(source/"usb_b/screen.png",SCREEN)
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(dict(**head,cases=rows),indent=2)+"\n","ascii",newline="\n")
    if args.review or args.record:
        require(sha256(SCREEN.read_bytes())==rows["usb_b"]["screen_sha256"],"foto de Q35")
    if args.review:
        from tools.amd.retire_media import expected
        menu = json.loads((ROOT/"Reports/usb14-menu.json").read_bytes())
        require(menu["files"]==expected(True,True,True,True,True) and
                menu["menu"]["keys"]==["down"]*7+["ret"] and menu["menu"]["waited_without_keys_ms"]>=3200
                and menu["menu"]["default_sha256"]!=menu["menu"]["selected_sha256"]
                and menu["state"]=="qemu" and menu["physical_boot_verified"] is False
                and menu["pci_writes_after_entry"]==0 and
                menu["screen_sha256"]==rows["usb_b"]["screen_sha256"],"menu 14")
        metal = json.loads((ROOT/"Reports/metal-0e8dd33.json").read_bytes())
        photo = ROOT/"Reports/metal-0e8dd33.png"
        require(metal["state"]=="metal" and metal["profile"]=="usb_b" and
                metal["photo"]==photo.name and sha256(photo.read_bytes())==metal["photo_sha256"]
                and metal["files_checked_after_boot"]==menu["files"]
                and metal["panel_hex"]["fase_perfil"]=="09 01","evidencia Ryzen 14")
        print("Ryzen 14. Huellas de foto y menu cotejadas. USB B bloqueado.")
    print("GREEN Q35 14",len(tests),"casos. Sin concesiones.")


if __name__=="__main__":
    main()
