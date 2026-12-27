"""Prueba de arranque de inventario. Solo la ESP temporal de QEMU."""
import argparse
import json
import re
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

from tools.input.input_bench import boot
from tools.metal.metal_contract import CONFIG, EFI, REPORT, SITES, analyze, assemble
from tools.metal.metal_cases import variants
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.core.resources import process_seconds, source_lines

SCREEN = ROOT/"Reports/metal-probe.png"


def validate_screen(case, image, labels, values):
    lines = 4+len(values)//2
    # Reconstruccion desde los valores medidos y la fuente del binario verificado.
    # Nunca se genera la evidencia visual. La captura procede de QMP.
    def data(label,n):
        pos = PAGE+labels[label]
        return image[pos:pos+n]
    panel = bytearray(data("panel",lines*32))
    font = data("glyphs",64*5)
    for n in range(lines-4):
        pos = 32*(2+n)+13
        panel[pos:pos+17] = f"{values[n*2]:08X} {values[n*2+1]:08X}".encode()
    if values[0]==9:
        panel[-32:] = data("shared" if "shared" in labels and max(values[8],values[12])>2 else "complete",32)
    header,dimensions,maximum,pixels = (case/"screen.ppm").read_bytes().split(b"\n",3)
    require((header,dimensions,maximum)==(b"P6",b"800 600",b"255") and len(pixels)==800*600*3,"captura")
    for y in range(lines*24):
        color = 0xabb9d4
        if y<72:
            color = 0x31ebce if y<48 or values[0]==9 else 0xff7869
        elif y>=(lines-2)*24:
            color = 0xffbe61
        bit = y%24//2-2
        expected = bytearray()
        for col in range(32):
            glyph = (panel[y//24*32+col]-32)*5
            for index in range(-1,7):
                ink = 0<=bit<7 and 0<=index<5 and font[glyph+index]&(1<<bit)
                expected += (color if ink else 0x090f20).to_bytes(3,"big")*2
        require(pixels[y*2400:y*2400+1536]==expected,f"fila {y}")
    return sha256((case/"screen.png").read_bytes())


def check_tables(mem, base, labels):
    # Verificar tambien las ausencias. La hoja UC ya se retiro.
    words = list(struct.unpack_from("<2048Q",mem,5*PAGE))
    want = [0]*2048
    for slot,n in ((511,6),(512+510,7),(1024,8)):
        want[slot]=base+n*PAGE+3
    for n in range(9):
        if n!=3:
            want[1536+n] = (base+n*PAGE) | (1 if n in (0,2) else 3) | (1<<63 if n else 0)
    if 'dte_pool' in labels:
        for n in range(9,45):
            want[1536+n] = (base+n*PAGE) | (1<<63) | 1
        want[1536+45] = (base+45*PAGE) | 1
    if "quarantine" in labels:
        want[1536+9] = (base+9*PAGE) | 1
    require(all((v & ~0x60 if w else v)==w for v,w in zip(words,want)),"mapa residual")
    trap = struct.pack("<HHBBHII",labels["trap"],8,0,0x8e,0x8000,0xffffffff,0)
    require(mem[2*PAGE:2*PAGE+512]==trap*32 and not any(mem[3*PAGE:4*PAGE]),"IDT o guarda")


def observe(m,case,proc,image,labels,status):
    m.command("stop")
    regs = m.command("human-monitor-command",**{"command-line":"info registers"})
    def reg(key):
        return int(re.search(key+r"=([0-9a-fA-F]+)",regs)[1],16)
    debug = (case/"debug.log").read_text("ascii")
    require(debug==status and "HLT=1" in regs and "CPL=0" in regs and not reg("RFL")&0x600
            and reg("RIP")==H+labels["halt.idle"]+1 and reg("RSP")==H+5*PAGE,
            f"parada {case.name} {debug}")
    result = dict(debug=debug,cpu_seconds=process_seconds(proc))
    if status=="F":
        return result
    usb_b = "dte_pool" in labels
    fence = "quarantine" in labels
    frames = 46 if usb_b else 10 if fence else 9
    if status in "05789":
        base = reg("CR3")-5*PAGE
    else:
        exe = m.memory(H+labels["executable_address_response"])
        base = m.memory(exe+8)
    require(0x100000<=base<=128*1024*1024-frames*PAGE and not base%PAGE,"base ELF")
    m.command("pmemsave",val=base,size=frames*PAGE,filename="ram.bin")
    mem = (case/"ram.bin").read_bytes()
    require(mem[:labels["code_end"]]==image[PAGE:PAGE+labels["code_end"]],"RX alterado")
    if usb_b or fence:
        start = (frames-1)*PAGE
        require(mem[start:labels["aux_end"]]==image[3*PAGE:3*PAGE+labels["aux_end"]-start],
                "auxiliar alterado")
    values = list(struct.unpack_from("<38I" if usb_b or fence else "<30I",mem,labels["results"]))
    require(values[0]==int(debug),"fase")
    if status in "05789":
        require(reg("CR3")==struct.unpack_from("<Q",mem,labels["closed_root"])[0] and
                reg("CR3")!=struct.unpack_from("<Q",mem,labels["old_root"])[0],"CR3 privado")
        check_tables(mem,base,labels)
        if status=="0":
            target = labels["guard"] - int(case.name=="readonly")
            require(reg("CR2")==H+target,"origen #PF")
    m.command("screendump", filename="screen.ppm")
    m.command("screendump", filename="screen.png",format="png")
    result.update(values=values,screen_sha256=validate_screen(case,image,labels,values))
    if status=="9" and not fence:
        devices = m.command("query-pci")[0]["devices"]
        port, = [d for d in devices if "pci_bridge" in d]
        children = port["pci_bridge"]["devices"]
        usb, = [d for d in children if d["qdev_id"]=="input_xhci"]
        require(values[8]==1+len(children) and values[10]==usb["bus"]*256+usb["slot"]*8+usb["function"]
                and values[11]==usb["irq_pin"]+256*usb["irq"],"topologia QMP")
    return result


def verify(name,row,status,image,*,sampled=False):
    require(row["debug"]==status and row["sha256"]==sha256(image) and row["amdvi_writes"]==0,"perfil "+name)
    require(row["efr_read"]==(status in "579"),"lectura EFR "+name)
    if status=="F":
        return
    values = row["values"]
    require(len(values)==30 and values[:2]==[int(status),0] and len(row["screen_sha256"])==64,"estado")
    if status=="9":
        members = 3 if name=="shared_group" else 2
        require(values[2:8]==[0x29d3,0,0,0,23,0] and values[8:16]==[members,members,256,0xa01,0,0,0,0]
                and values[16:20]==[0x101,0,0x5f,0] and values[22:]==[1,0,8,0,65536,0,0,0],
                "grupo, pin o ruta "+name)
    if status=="3":
        require(not any(values[2:]),"datos despues del rechazo")
    if status=="7" and not sampled:
        require(not any(values[26:]),"ruta publicada sin indice")


def package(folder, files):
    archive = folder/"BMO-X2_R-PCI.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(folder/"normal/esp"/name,name)
    with zipfile.ZipFile(archive) as z:
        require({n:sha256(z.read(n)) for n in z.namelist()}==files,"ZIP")
    print(archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    (ROOT/"build/host").mkdir(exist_ok=True,parents=True)
    folder = Path(tempfile.mkdtemp(prefix="metal-pci-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,labels,hashes = assemble(folder/"a")
    require((image,labels,hashes)==assemble(folder/"b"),"ELF no reproducible")
    pin,sites = analyze(image,labels,hashes)
    require(pin==manifest["metal_probe"] and (ROOT/SITES).read_bytes()==sites.encode(),"contrato")
    files = {"EFI/BOOT/BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":sha256((ROOT/CONFIG).read_bytes()),"entry.elf":sha256(image)}
    require(files["EFI/BOOT/BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"cargador")
    require(run("nasm","-v").startswith("NASM version 3.02 "),"NASM")
    changes = [64+4,120+40,PAGE,PAGE+labels["map_page"],PAGE+labels["draw"],PAGE+labels["gdtr"],
               PAGE+labels["zen_tables"],PAGE+labels["candidates"],PAGE+labels["branch"]]
    for pos in changes:
        other = bytearray(image)
        other[pos] ^= 1
        try:
            changed,_ = analyze(bytes(other),labels,hashes)
        except ValueError:
            continue
        require(changed!=pin,"mutacion omitida")
    probes = variants(image,labels)
    head = dict(state="qemu",machine="Q35 TCG 128 MiB, OVMF, puerto y xHCI",files=files,
                critical_bytes=pin["bytes"],state_bytes=pin["state_bytes"],data_bytes=pin["data_bytes"],
                elf_bytes=len(image),panel_pixels=512*456,permissions=[],cpu_w=None,cpu_c=None,mutations=len(changes))
    if args.review:
        report = json.loads((ROOT/REPORT).read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(probes),"resumen")
        require(sha256(SCREEN.read_bytes())==report["cases"]["normal"]["screen_sha256"],"captura")
    else:
        report = dict(**head,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    for name,(elf,status) in probes.items():
        if not args.review:
            case = folder/name
            row = boot(case,elf,lambda m,c,p:observe(m,c,p,elf,labels,status),True)
            trace = (case/"trace").read_text()
            report["cases"][name]=dict(**row,sha256=sha256(elf),amdvi_writes=trace.count("amdvi_mmio_write"),
                                       efr_read="AMDVI_MMIO_EXT_FEATURES read addr 0x30, size 8" in trace)
            print(name,row["debug"],flush=True)
        verify(name,report["cases"][name],status,elf)
    if not args.review:
        require({p.relative_to(folder/"normal/esp").as_posix():sha256(p.read_bytes())
                 for p in (folder/"normal/esp").rglob("*") if p.is_file()}==files,"ESP cambiada")
        package(folder,files)
        target = ROOT/REPORT if args.record else folder/"report.json"
        if args.record:
            shutil.copyfile(folder/"normal/screen.png",SCREEN)
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU",len(probes),"casos de inventario, 0 concesiones")


if __name__=="__main__":
    main()
