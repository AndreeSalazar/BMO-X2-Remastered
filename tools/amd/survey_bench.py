"""Sondas visuales BSP y MASTER + AP en una ESP virtual con la ruta del equipo."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_bench import configure, host_check
from tools.amd.parked_bench import parked
from tools.core.qmp import registers
from tools.amd.survey_contract import REPORT, AP_REPORT, analyze
from tools.amd.ap_controls import ap_cases, check_aps, check_result
from tools.amd import ipi_controls, ipi_contract
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import EFI, SURVEY_CONFIG, AP_CONFIG, IPI_CONFIG, assemble
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256


def verify_media(root,files):
    """Solo lectura. La raiz indica el volumen FAT, nunca el disco completo."""
    directory = root/"EFI"/"BMO-X2"
    for name,expected in files.items():
        path = directory/name
        require(path.is_file() and sha256(path.read_bytes())==expected,"Sonda distinta: "+str(path))
    print("Sonda verificada en",directory,"(3 archivos, solo lectura)")


def machine(args,name,bridge):
    args = configure(args,name,bridge)
    if name=="inactive":
        args[args.index("-smp")+1] = "12,maxcpus=32,sockets=1,cores=16,threads=2"
    return args


def probes(image,l,ap=False,ipi=False,retire=False):
    def patch(key,n,old,new):
        a = PAGE+l[key]+n
        require(image[a:a+len(old)]==old and len(new)==len(old),"control "+key)
        return image[:a]+new+image[a+len(new):]
    zero = bytes.fromhex("31c09090909090")
    host = json.loads((ROOT/"Reports/amd-mp.json").read_bytes())["host"]
    host_check(host)
    bsp = next(r for r in host["rows"] if not r["apic"])
    def replay(core):
        # Solo copias de control. Preparar EBX y ECX y sustituir CPUID por EAX=0.
        pos = PAGE+l["topology"]+15
        old = image[pos:pos+27]
        require(old[:2]==(b"\x73\x51" if ap else b"\x73\x4e") and old[-2:]==b"\x0f\xa2"
                and bsp["extended"]==0,"replay")
        return patch("topology",15,old,b"\xbb"+struct.pack("<I",core)+b"\xb9"+
                     struct.pack("<I",bsp["ecx"])+b"\x90"*4+old[14:-2]+b"\x31\xc0")
    cases = dict(normal=(image,"9"),repeat=(image,"9"),inactive=(image,"7"),
                replay=(replay(bsp["ebx"]),"9"),bad_core=(replay(0),"6"),
                vendor=(image,"3"),model=(image,"3"),single=(image,"5"),no_smt=(image,"7"),
                no_topology=(image,"6"),
                duplicate=(patch("survey.enabled",8,bytes.fromhex("0fb64603"),zero[:4]),"5"),
                no_fb=(patch("_start",23,bytes.fromhex("488b0542100000"),zero),"F"),
                no_rsdp=(patch("inventory.root",0,bytes.fromhex("488b05690f0000"),zero),"2"))
    if retire:
        inject = ipi_controls.identity_cases(cases,patch,l)
        inject("kept","open_local.remove",2,"48870578b50000","90"*7)
        inject("wrong_frame","confirm_fault",31,"08","09")
        inject("stale","confirm_fault.accept",3,"02","01")
        inject("missing","confirm_fault.accept",14,"f0440fab057c060000","90"*9)
    elif ipi:
        ipi_controls.add_cases(cases,patch,l)
    elif ap:
        ap_cases(cases,patch,l,host)
    return cases


def sample(m,c,p,blob,l,status,ap=False,ipi=False):
    m.command("stop")
    regs = registers(m,0)
    def reg(key):
        return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
    debug = (c/"debug.log").read_text("ascii")
    require(debug==status and "CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x600
            and reg("RIP")==H+l["halt.idle"]+1 and reg("RSP")==H+l["stack_top"],c.name+" "+debug)
    row = dict(debug=debug,cpu_seconds=process_seconds(p))
    if ipi:
        row.update(ipi_controls.inspect(m,c,blob,l,status))
        if status!="F":
            for ext in ("ppm","png"):
                m.command("screendump",filename="screen."+ext,format=ext)
            row["screen_sha256"] = validate_screen(c,blob,l,row["values"])
        return row
    if ap:
        row.update(check_aps(m,c.name,l,status))
    if status=="F":
        return row
    exe = m.memory(H+l["executable_address_response"])
    base = m.memory(exe+8)
    size = (4 if ap else 3)*PAGE
    require(0x100000<=base<=128*1024*1024-size and not base%PAGE,"base fisica")
    m.command("pmemsave",val=base,size=size,filename="ram.bin")
    mem = (c/"ram.bin").read_bytes()
    require(mem[:l["code_end"]]==blob[PAGE:PAGE+l["code_end"]] and not any(mem[2*PAGE:3*PAGE-8]),
            "codigo o pila")
    if ap:
        used = row["ap_stack"]
        require(not any(mem[3*PAGE:-8]) and int.from_bytes(mem[-8:],"little")==
                (H+l["ap_entry"]+23 if used else 0),"pila AP")
    values = list(struct.unpack_from("<26I" if ap else "<20I",mem,l["results"]))
    for ext in ("ppm","png"):
        m.command("screendump",filename="screen."+ext,format=ext)
    if not ap and c.name in ("normal","repeat"):
        row["halted_aps"] = len(parked(m))
    return dict(**row,values=values,screen_sha256=validate_screen(c,blob,l,values))


def validate(name,row,blob,status,ap=False,ipi=False,retire=False):
    require(row["debug"]==status and row["sha256"]==sha256(blob) and row["amdvi_events"]==0,name)
    if ipi:
        ipi_controls.validate(name,row,status)
    elif ap and not retire:
        check_result(name,row,status)
    if status=="F":
        return
    v = row["values"]
    require(len(v)==(26 if ap else 20) and v[0]==int(status) and len(row["screen_sha256"])==64,name)
    if status=="9" or name=="inactive":
        require(v[2:4]==[0xa20f12,0] and v[4]&0x07810261==0x07810261 and v[5]&0x20100800==0x20100800
                and v[6:8]==[0xfee00900,0] and v[9:14]==[1,12,20 if name=="inactive" else 0,4095,1]
                and v[19]==2 and v[1]==(0x8000001e if name=="replay" else 11),name+" perfil "+str(v))
        if name=="replay":
            require(v[16:19]==[0,256,0],"hoja AMD de control")
        if not ap and name in ("normal","repeat"):
            require(row["halted_aps"]==11,"AP activos")
    elif name in ("single","duplicate"):
        require(v[10]==v[12]==1,"recuento parcial")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--record",action="store_true")
    modes.add_argument("--review",action="store_true")
    parser.add_argument("--media",type=Path,help="Cotejar EFI/BMO-X2 en la raiz indicada sin modificarla")
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--ap",action="store_true",help="Sonda 02 MASTER y APIC 02")
    profiles.add_argument("--ipi",action="store_true",help="Sonda 03 MASTER y once AP por IPI")
    args = parser.parse_args()
    ipi = args.ipi
    ap = args.ap or ipi
    profile = "ryzen_ipi" if ipi else "ryzen_ap" if ap else "ryzen_survey"
    evidence = ROOT/(ipi_contract.REPORT if ipi else AP_REPORT if ap else REPORT)
    screen = evidence.with_suffix(".png")
    source_lines(ROOT)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="survey-",dir=host))
    print(folder,flush=True)
    image,l,deps = assemble(folder/"first",survey=True,ap=ap,ipi=ipi)
    require((image,l,deps)==assemble(folder/"repeat-build",survey=True,ap=ap,ipi=ipi),"enlace distinto")
    def contract(blob):
        return ipi_contract.analyze(blob,l,deps) if ipi else analyze(blob,l,deps,ap)
    pin,sites = contract(image)
    require(pin==manifest[profile] and sites==(ROOT/pin["sites"]).read_bytes(),"contrato")
    changes = [68,124,2*PAGE+48,PAGE+l["survey.enabled"],PAGE+l["halt"],PAGE+l["draw.store"],
               PAGE+image[PAGE:PAGE+l["code_end"]].index(b"\x0f\x32")]
    if ipi:
        changes.extend(PAGE+l[k] for k in ("prepare_map.send","prepare_map.page","ipi_entry",
            "slot.amd","slot.control","install","open_local","interrupt","awake","sleep",
            "expired","terminal","dispatch.busy","dispatch.send","close_map","mp_span.found"))
    elif ap:
        changes.extend(PAGE+l[k] for k in ("master_ap.send","master_ap.idle_send","ap_entry",
                       "ap_park","idle_entry","identify.amd","mp_span.found","master_ap.wait"))
    for offset in changes:
        copy = bytearray(image)
        copy[offset] ^= 1
        try:
            other,_ = contract(bytes(copy))
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":deps[IPI_CONFIG if ipi else AP_CONFIG if ap else SURVEY_CONFIG]}
    cases = probes(image,l,ap,ipi)
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"]
            and all(m["negative"] in cases for m in pin["modules"].values()),"EFI o controles")
    if args.media:
        verify_media(args.media,files)
    header = dict(state="qemu",files=files,profile=profile,permissions=[],frozen=False,
                  code_bytes=pin["bytes"],data_bytes=pin["data_bytes"],elf_bytes=len(image),
                  panel_pixels=512*(408 if ap else 336),mutations=len(changes),cpu_w=None,cpu_c=None)
    if args.review:
        report = json.loads(evidence.read_bytes())
        require(all(report[k]==v for k,v in header.items()) and set(report["cases"])==set(cases)
                and report["cases"]["normal"]["screen_sha256"]==sha256(screen.read_bytes()),"evidencia")
    else:
        report = dict(**header,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status) in cases.items():
        if not args.review:
            case = folder/name
            def capture(m,c,p):
                return sample(m,c,p,blob,l,status,ap,ipi)
            row = boot(case,blob,capture,local=True,configure_machine=machine,
                       survey="ipi" if ipi else "ap" if ap else True)
            actual = {p.name:sha256(p.read_bytes()) for p in (case/"esp/EFI/BMO-X2").iterdir()}
            require(actual==dict(files,**{"entry.elf":sha256(blob)}),"ESP "+name)
            report["cases"][name] = dict(**row,sha256=sha256(blob),
                                          amdvi_events=(case/"trace").read_text().count("amdvi_"))
            print(name,row.get("values",status),flush=True)
        validate(name,report["cases"][name],blob,status,ap,ipi)
    require(report["cases"]["normal"]["screen_sha256"]==report["cases"]["repeat"]["screen_sha256"],
            "panel inestable")
    if args.media and not args.review:
        verify_media(args.media,files)
    if not args.review:
        if args.record:
            shutil.copyfile(folder/"normal/screen.png",screen)
        target = evidence if args.record else folder/"survey.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU",profile,len(cases),"casos sin entrega")


if __name__=="__main__":
    main()
